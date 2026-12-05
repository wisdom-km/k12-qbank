import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { loadBranding } from "./branding.js";
import { applyPreferences } from "./preferences.js";
import { AppRoutes } from "./routes.jsx";
import "./styles.css";
import "./styles_studio.css";

applyPreferences();
loadBranding();

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  </StrictMode>,
);
