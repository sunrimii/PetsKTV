import { createApp } from 'vue';
import PlayerPage from './pages/PlayerPage.vue';
import { t } from './locales/i18n';
import './styles/home.css';
import './styles/player.css';
import './styles/lyrics-editor.css';

const app = createApp(PlayerPage);
app.config.globalProperties.t = t;
app.mount('#app');
