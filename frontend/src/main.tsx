import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Route, Routes, Link } from "react-router-dom";
import App from "./App";
import RunDetail from "./RunDetail";
import "./styles.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <BrowserRouter>
      <header className="topbar">
        <Link to="/" className="brand">
          chaos-agent
        </Link>
        <span className="muted">resilience experiments · RTO/RPO · cascade analysis</span>
      </header>
      <main>
        <Routes>
          <Route path="/" element={<App />} />
          <Route path="/runs/:runId" element={<RunDetail />} />
        </Routes>
      </main>
    </BrowserRouter>
  </React.StrictMode>
);
