import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import "@fontsource-variable/inter";

import App from "./App";
import "./theme.css";
import { ErrorBoundary, Overlays } from "./ui";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ErrorBoundary>
      <App />
      <Overlays />
    </ErrorBoundary>
  </StrictMode>,
);
