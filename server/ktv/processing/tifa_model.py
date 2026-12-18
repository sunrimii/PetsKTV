"""Inference-only PyTorch architecture for the OpenVPI TIFA 1.0 checkpoint.

Module and parameter names match the published checkpoint. Training options,
alternative backbones and padding for multi-track batches are not supported.
"""

import torch
from torch import nn
from torch.nn import functional as F


DIM = 256
HEADS = 8
HEAD_DIM = 64
VOCAB_SIZE = 256


def norm(size: int = DIM) -> nn.RMSNorm:
    return nn.RMSNorm(size, eps=1e-6)


def depthwise(channels: int, kernel: int) -> nn.Conv1d:
    return nn.Conv1d(channels, channels, kernel, padding=kernel // 2, groups=channels)


class Scale(nn.Module):
    def __init__(self):
        super().__init__()
        self.scale = nn.Parameter(torch.ones(DIM))

    def forward(self, x):
        return x * self.scale


class FeedForward(nn.Module):
    def __init__(self):
        super().__init__()
        self.ln1 = nn.Linear(DIM, DIM * 8)
        self.ln2 = nn.Linear(DIM * 4, DIM)

    def forward(self, x):
        activation, gate = self.ln1(x).chunk(2, dim=-1)
        return self.ln2(F.gelu(activation) * gate)


class ConvGate(nn.Module):
    def __init__(self, kernel: int):
        super().__init__()
        self.pw1 = nn.Conv1d(DIM, DIM * 2, 1)
        self.norm = norm()
        self.dw = depthwise(DIM, kernel)
        self.pw2 = nn.Conv1d(DIM, DIM, 1)

    def forward(self, x):
        signal, gate = F.gelu(self.pw1(x.transpose(1, 2))).chunk(2, dim=1)
        gate = self.norm(gate.transpose(1, 2)).transpose(1, 2)
        return self.pw2(signal * F.gelu(self.dw(gate))).transpose(1, 2)


def rotary(length: int, device: torch.device):
    inverse_frequency = 1 / (10000 ** (torch.arange(0, HEAD_DIM, 2, device=device).float() / HEAD_DIM))
    angle = torch.outer(torch.arange(length, device=device).float(), inverse_frequency)
    return angle.cos(), angle.sin()


def rotate(x, position):
    cos, sin = position
    even, odd = x[..., ::2], x[..., 1::2]
    return torch.stack((even * cos - odd * sin, odd * cos + even * sin), dim=-1).flatten(-2)


class JointAttention(nn.Module):
    def __init__(self):
        super().__init__()
        for stream in ('token', 'x'):
            self.add_module(f'{stream}_norm', norm())
            self.add_module(f'{stream}_qkv', nn.Linear(DIM, HEADS * HEAD_DIM * 3))
            self.add_module(f'{stream}_q_norm', norm(HEAD_DIM))
            self.add_module(f'{stream}_k_norm', norm(HEAD_DIM))
            self.add_module(f'{stream}_out', nn.Linear(HEADS * HEAD_DIM, DIM))

    def project(self, x, stream, position):
        normalized = getattr(self, f'{stream}_norm')(x)
        projected = getattr(self, f'{stream}_qkv')(normalized).chunk(3, dim=-1)
        query, key, value = [part.unflatten(-1, (HEADS, HEAD_DIM)).transpose(1, 2) for part in projected]
        query = getattr(self, f'{stream}_q_norm')(query)
        key = getattr(self, f'{stream}_k_norm')(key)
        return rotate(query, position), rotate(key, position), value

    def forward(self, audio, tokens, audio_position, token_position, token_mask):
        audio_qkv = self.project(audio, 'x', audio_position)
        token_qkv = self.project(tokens, 'token', token_position)
        query, key, value = [torch.cat(pair, dim=2) for pair in zip(token_qkv, audio_qkv)]
        output = F.scaled_dot_product_attention(query, key, value)
        output = output.transpose(1, 2).flatten(-2)
        token_output, audio_output = output.split((tokens.size(1), audio.size(1)), dim=1)
        return self.x_out(audio_output), self.token_out(token_output).masked_fill(~token_mask, 0)


class AttentionConv(nn.Module):
    def __init__(self):
        super().__init__()
        self.jattn = JointAttention()
        for stream, conv_kernel, merge_kernel in (('x', 31, 31), ('token', 7, 5)):
            self.add_module(f'c_{stream}', ConvGate(conv_kernel))
            self.add_module(f'c_norm_{stream}', norm())
            self.add_module(f'merge_dw_conv_{stream}', depthwise(DIM * 2, merge_kernel))
            self.add_module(f'merge_linear_{stream}', nn.Linear(DIM * 2, DIM))

    def merge(self, signal, attended, stream):
        conv = getattr(self, f'c_{stream}')(getattr(self, f'c_norm_{stream}')(signal))
        combined = torch.cat((attended, conv), dim=-1)
        combined = combined + getattr(self, f'merge_dw_conv_{stream}')(combined.transpose(1, 2)).transpose(1, 2)
        return getattr(self, f'merge_linear_{stream}')(combined)

    def forward(self, audio, tokens, audio_position, token_position, token_mask):
        audio_attention, token_attention = self.jattn(audio, tokens, audio_position, token_position, token_mask)
        return self.merge(audio, audio_attention, 'x'), self.merge(tokens, token_attention, 'token')


class Block(nn.Module):
    def __init__(self):
        super().__init__()
        self.attn = AttentionConv()
        for stream in ('x', 'token'):
            self.add_module(f'layer_scale_jpac_{stream}', Scale())
            for stage in ('ffn1', 'ffn2'):
                self.add_module(f'{stage}_{stream}', FeedForward())
                self.add_module(f'norm_{stage}_{stream}', norm())
                self.add_module(f'layer_scale_{stage}_{stream}', Scale())

    def feed_forward(self, signal, stage, stream):
        name = f'{stage}_{stream}'
        residual = getattr(self, name)(getattr(self, f'norm_{name}')(signal))
        return signal + getattr(self, f'layer_scale_{name}')(residual)

    def forward(self, audio, tokens, audio_position, token_position, token_mask):
        audio = self.feed_forward(audio, 'ffn1', 'x')
        tokens = self.feed_forward(tokens.masked_fill(~token_mask, 0), 'ffn1', 'token').masked_fill(~token_mask, 0)
        audio_attention, token_attention = self.attn(audio, tokens, audio_position, token_position, token_mask)
        audio = audio + self.layer_scale_jpac_x(audio_attention)
        tokens = (tokens + self.layer_scale_jpac_token(token_attention)).masked_fill(~token_mask, 0)
        return self.feed_forward(audio, 'ffn2', 'x'), self.feed_forward(tokens, 'ffn2', 'token')


class Backbone(nn.Module):
    def __init__(self):
        super().__init__()
        self.audio_input_proj = nn.Linear(80, DIM)
        self.text_input_proj = nn.Linear(DIM, DIM)
        self.layers = nn.ModuleList(Block() for _ in range(8))
        self.output_norm_x = norm()
        self.output_norm_token = norm()
        self.output_proj_x = nn.Linear(DIM, DIM + VOCAB_SIZE)
        self.output_proj_token = nn.Linear(DIM, DIM + VOCAB_SIZE)

    def forward(self, audio, tokens, token_mask):
        audio_position = rotary(audio.size(1), audio.device)
        token_position = rotary(tokens.size(1), tokens.device)
        audio = self.audio_input_proj(audio)
        tokens = self.text_input_proj(tokens)
        for layer in self.layers:
            audio, tokens = layer(audio, tokens, audio_position, token_position, token_mask)
        return self.output_proj_x(self.output_norm_x(audio)), self.output_proj_token(self.output_norm_token(tokens))


class TifaModel(nn.Module):
    def __init__(self):
        super().__init__()
        self.token_embedding = nn.Embedding(VOCAB_SIZE, DIM, padding_idx=0)
        self.backbone = Backbone()

    def forward(self, mel, phones):
        audio, tokens = self.backbone(mel.unsqueeze(0), self.token_embedding(phones.unsqueeze(0)), phones.ne(0).view(1, -1, 1))
        return audio[0, :, :DIM], tokens[0, :, :DIM], tokens[0, :, DIM:]
