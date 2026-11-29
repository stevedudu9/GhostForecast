import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/instrument-sans";
import App from "./App";
import "./styles.css";

const root = document.getElementById("root");
if (!root) {
  throw new Error("Missing app root");
}

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
