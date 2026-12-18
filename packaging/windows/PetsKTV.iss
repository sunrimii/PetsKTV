#define LlamaBaseUrl "https://github.com/ggml-org/llama.cpp/releases/download/b13373/"
#ifndef BuildVersion
  #define BuildVersion "0.1.0-preview"
#endif
#ifndef ReleaseRepo
  #define ReleaseRepo ""
#endif

[Setup]
AppId=PetsKTV
AppName=PetsKTV
AppVersion={#BuildVersion}
DefaultDirName={autopf}\PetsKTV
DefaultGroupName=PetsKTV
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableDirPage=auto
OutputBaseFilename=PetsKTV-Setup
SetupIconFile=petsktv.ico
UninstallDisplayIcon={code:AppDirectory}\petsktv.ico
ArchiveExtraction=full
Compression=lzma2/fast

[Files]
Source: "petsktv.ico"; DestDir: "{code:AppDirectory}"; Flags: ignoreversion
Source: "{#AppPath}\*"; DestDir: "{code:AppDirectory}"; Excludes: "uv.exe,pyproject.toml,uv.lock,python-windows.tar.gz"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "{#AppPath}\uv.exe"; Flags: dontcopy
Source: "{#AppPath}\pyproject.toml"; Flags: dontcopy
Source: "{#AppPath}\uv.lock"; Flags: dontcopy
Source: "{#AppPath}\python-windows.tar.gz"; Hash: "6d08094757f2f7a0dc7bd6f64bdbd4cab2210c4ba203344cd496b1d506c0379e"; Flags: dontcopy
Source: "{tmp}\llama-gpu.zip"; DestDir: "{code:AppDirectory}\.tools\llama-gpu"; ExternalSize: 868312861; Flags: external extractarchive recursesubdirs ignoreversion; Check: UseCUDA
Source: "{tmp}\cudart.zip"; DestDir: "{code:AppDirectory}\.tools\llama-gpu"; ExternalSize: 574138880; Flags: external extractarchive recursesubdirs ignoreversion; Check: UseCUDA

[InstallDelete]
Type: filesandordirs; Name: "{code:AppDirectory}\python"
Type: filesandordirs; Name: "{code:AppDirectory}\.tools\llama-gpu"

[UninstallDelete]
Type: filesandordirs; Name: "{code:AppDirectory}\..\runtimes"
Type: filesandordirs; Name: "{code:AppDirectory}\..\python"
Type: filesandordirs; Name: "{code:AppDirectory}\..\python-bin"
Type: filesandordirs; Name: "{code:AppDirectory}\..\uv-cache"

[INI]
Filename: "{code:AppDirectory}\installed.ini"; Section: "PetsKTV"; Key: "Installed"; String: "1"; Flags: uninsdeletesection
Filename: "{code:AppDirectory}\installed.ini"; Section: "PetsKTV"; Key: "Version"; String: "{#BuildVersion}"
Filename: "{code:AppDirectory}\installed.ini"; Section: "PetsKTV"; Key: "ReleaseRepo"; String: "{#ReleaseRepo}"

[Icons]
Name: "{group}\PetsKTV"; Filename: "{code:RuntimePython|pythonw}"; Parameters: "-E -m server.ktv.main --open-browser"; WorkingDir: "{code:AppDirectory}"; IconFilename: "{code:AppDirectory}\petsktv.ico"

[Run]
Filename: "{code:RuntimePython|pythonw}"; Parameters: "-E -m server.ktv.main --open-browser"; WorkingDir: "{code:AppDirectory}"; Description: "Launch PetsKTV"; Flags: nowait postinstall skipifsilent

[Code]
var
  CUDASelected: Boolean;
  Downloads: TDownloadWizardPage;
  RuntimeProgress: TOutputMarqueeProgressWizardPage;
  RuntimeDir: String;

procedure InitializeWizard;
begin
  Downloads := CreateDownloadPage('Downloading PetsKTV acceleration tools',
    'Only the required packages are downloaded.', nil);
  RuntimeProgress := CreateOutputMarqueeProgressPage('Installing Python packages',
    'Packages are installed only into PetsKTV''s private Python environment.');
end;

function AppDirectory(Param: String): String;
begin
  Result := ExpandConstant('{app}');
  { Preview installers registered the app subdirectory itself as the destination. }
  if GetIniString('PetsKTV', 'Installed', '', Result + '\installed.ini') <> '1' then
    Result := AddBackslash(Result) + 'app';
end;

function RuntimePython(Param: String): String;
begin
  Result := RuntimeDir + '\.venv\Scripts\' + Param + '.exe';
end;

procedure ShowUvOutput(const S: String; const Error, FirstLine: Boolean);
begin
  Log(S);
  RuntimeProgress.SetText('Preparing PetsKTV Python packages...', S);
end;

procedure InstallRuntime;
var
  Root, BootstrapDir, Variant, PythonDir, PythonExe, PythonReady: String;
  Status: Integer;
begin
  Root := ExpandFileName(ExpandConstant('{code:AppDirectory}\..'));
  BootstrapDir := ExpandConstant('{tmp}');
  ExtractTemporaryFile('uv.exe');
  ExtractTemporaryFile('pyproject.toml');
  ExtractTemporaryFile('uv.lock');
  if CUDASelected then Variant := 'cuda' else Variant := 'cpu';
  RuntimeDir := Root + '\runtimes\' + Variant + '-' + Copy(GetSHA256OfFile(BootstrapDir + '\uv.lock'), 1, 12);
  PythonDir := Root + '\python\cpython-3.11.18-20261215';
  PythonExe := PythonDir + '\python\python.exe';
  PythonReady := PythonDir + '\ready';
  RuntimeProgress.SetText('Preparing PetsKTV Python packages...', '');
  RuntimeProgress.Show;
  try
    if not FileExists(PythonExe) or not FileExists(PythonReady) then begin
      if not ForceDirectories(PythonDir) then RaiseException('Could not create the private Python directory.');
      ExtractTemporaryFile('python-windows.tar.gz');
      ExtractArchive(BootstrapDir + '\python-windows.tar.gz', PythonDir, '', True, nil);
      ExtractArchive(PythonDir + '\python-windows.tar', PythonDir, '', True, nil);
      DeleteFile(PythonDir + '\python-windows.tar');
      if not FileExists(PythonExe) or not SaveStringToFile(PythonReady, '3.11.18', False) then
        RaiseException('Could not prepare the bundled Python interpreter.');
    end;
    if not ForceDirectories(RuntimeDir) or
      not CopyFile(BootstrapDir + '\pyproject.toml', RuntimeDir + '\pyproject.toml', False) or
      not CopyFile(BootstrapDir + '\uv.lock', RuntimeDir + '\uv.lock', False) then
      RaiseException('Could not prepare the private uv project.');
    if not ExecAndLogOutput(BootstrapDir + '\uv.exe',
      'sync --project "' + RuntimeDir + '" --locked --no-python-downloads --python "' + PythonExe + '"' +
      ' --cache-dir "' + Root + '\uv-cache" --no-active --no-progress --extra ' + Variant,
      BootstrapDir, SW_SHOWNORMAL, ewWaitUntilTerminated, Status, @ShowUvOutput) or
      (Status <> 0) or not FileExists(RuntimePython('python')) or not FileExists(RuntimePython('pythonw')) then
      RaiseException('Could not install PetsKTV''s Python packages. See the Setup log for details.');
  finally
    RuntimeProgress.Hide;
  end;
end;

function UseCUDA: Boolean;
begin
  Result := CUDASelected;
end;

function ForceCPU: Boolean;
var
  I: Integer;
begin
  Result := True;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), '/CPU') = 0 then Exit;
  Result := False;
end;

function CompatibleNVIDIA: Boolean;
var
  SMI, Line, Version: String;
  Output: TExecOutput;
  Status, I, At, Dot, Major, Minor: Integer;
begin
  Result := False;
  SMI := ExpandConstant('{sys}\nvidia-smi.exe');
  if not FileExists(SMI) then SMI := 'nvidia-smi.exe';
  if not ExecAndCaptureOutput(SMI, '', '', SW_SHOWNORMAL, ewWaitUntilTerminated, Status, Output) then Exit;
  if Status <> 0 then Exit;
  Version := '';
  for I := 0 to GetArrayLength(Output.StdOut) - 1 do begin
    Line := Output.StdOut[I];
    StringChangeEx(Line, 'CUDA UMD Version:', 'CUDA Version:', True);
    At := Pos('CUDA Version:', Line);
    if At > 0 then Version := Trim(Copy(Line, At + Length('CUDA Version:'), Length(Line)));
  end;
  Dot := Pos('.', Version);
  if Dot = 0 then Exit;
  Major := StrToIntDef(Copy(Version, 1, Dot - 1), 0);
  Delete(Version, 1, Dot);
  Minor := StrToIntDef(Copy(Version, 1, Pos(' ', Version + ' ') - 1), 0);
  if (Major < 12) or ((Major = 12) and (Minor < 8)) then Exit;
  if not ExecAndCaptureOutput(SMI, '--query-gpu=compute_cap --format=csv,noheader', '',
    SW_SHOWNORMAL, ewWaitUntilTerminated, Status, Output) then Exit;
  if Status <> 0 then Exit;
  for I := 0 to GetArrayLength(Output.StdOut) - 1 do begin
    Line := Trim(Output.StdOut[I]);
    Dot := Pos('.', Line);
    if (Dot > 0) and (StrToIntDef(Copy(Line, 1, Dot - 1), 0) >= 7) then Result := True;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  CUDASelected := not ForceCPU and CompatibleNVIDIA;
  try
    if CUDASelected then begin
      Downloads.Clear;
      Downloads.Add('{#LlamaBaseUrl}llama-b13373-bin-win-cuda-12.4-x64.zip', 'llama-gpu.zip',
        '9b1f87504e92b2f95c9beb091bba1c72e614465a2c36bfcfbba1e46768495e62');
      Downloads.Add('{#LlamaBaseUrl}cudart-llama-bin-win-cuda-12.4-x64.zip', 'cudart.zip',
        '8c79a9b226de4b3cacfd1f83d24f962d0773be79f1e7b75c6af4ded7e32ae1d6');
      Downloads.Show;
      try
        Downloads.Download;
      finally
        Downloads.Hide;
      end;
    end;
    InstallRuntime;
  except
    Result := GetExceptionMessage;
  end;
end;
