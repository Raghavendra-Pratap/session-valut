import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./styles.css";

try {
  const stored = localStorage.getItem("session-vault-theme");
  document.documentElement.setAttribute(
    "data-theme",
    stored === "light" ? "light" : "dark",
  );
} catch {
  document.documentElement.setAttribute("data-theme", "dark");
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
