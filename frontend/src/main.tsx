import React from "react";
import ReactDOM from "react-dom/client";
import { Dashboard } from "./pages/Dashboard";
import { BrowserRouter, Link, Route, Routes } from "react-router-dom";
import { SessionWorkspace } from "./pages/SessionWorkspace";
import "./styles.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode><BrowserRouter><Routes>
    <Route path="/" element={<Dashboard />} />
    <Route path="/sessions/:id/:stage" element={<SessionWorkspace />} />
    <Route path="*" element={<main className="workspace"><h2>Page not found</h2><Link to="/">Return to dashboard</Link></main>} />
  </Routes></BrowserRouter></React.StrictMode>,
);
