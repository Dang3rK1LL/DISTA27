import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

// The map modules stay separate native modules next to the built file, so
// they can be edited without Node. Only the interface is bundled.
const map='@map/';
export default defineConfig({
  plugins:[react(),tailwindcss()],
  resolve:{alias:[{find:/^@\//,replacement:new URL('./src/',import.meta.url).pathname.replace(/^\/([A-Z]:)/,'$1')}]},
  define:{'process.env.NODE_ENV':'"production"'},
  publicDir:false,
  build:{
    outDir:'../dista/web/atlas',emptyOutDir:false,target:'es2023',
    lib:{entry:'src/main.jsx',formats:['es'],fileName:()=>'ui.js',cssFileName:'atlas'},
    rollupOptions:{
      external:id=>id.startsWith(map),
      output:{minify:true,paths:id=>id.startsWith(map)?'./'+id.slice(map.length):id}
    }
  }
});
