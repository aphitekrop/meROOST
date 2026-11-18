import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { enableNativeDownloads } from "./native.js";
import App from "./App.jsx";
import { AuthProvider } from "./auth.jsx";
import ErrorBoundary from "./components/ErrorBoundary.jsx";
import { registerServiceWorker } from "./pwa.js";
import "@fontsource/nunito/latin-400.css";
import "@fontsource/nunito/cyrillic-400.css";
import "@fontsource/roboto/latin-400.css";
import "@fontsource/roboto/cyrillic-400.css";
import "@fontsource/pt-serif/latin-400.css";
import "@fontsource/pt-serif/cyrillic-400.css";
import "@fontsource/ibm-plex-mono/latin-400.css";
import "@fontsource/ibm-plex-mono/cyrillic-400.css";
import "./styles.css";
import "./responsive.css";
import "./autosize.js";
import "./scrollLock.js";
import "./appearance.js";

enableNativeDownloads();
registerServiceWorker();

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <BrowserRouter>
      <ErrorBoundary>
        <AuthProvider>
          <App />
        </AuthProvider>
      </ErrorBoundary>
    </BrowserRouter>
  </StrictMode>
);
