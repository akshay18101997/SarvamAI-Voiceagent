import "@fontsource-variable/figtree";
import "@fontsource-variable/newsreader/standard-italic.css";
import "@fontsource-variable/spline-sans-mono";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import "./styles/index.css";

const root = document.getElementById("root");
if (!root) throw new Error("index.html has no #root element");

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
