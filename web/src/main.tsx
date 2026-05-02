import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import App from "./App";
import Repos from "./pages/Repos";
import RepoView from "./pages/RepoView";
import FileView from "./pages/FileView";
import "./styles.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<App />}>
          <Route index element={<Repos />} />
          <Route path="repos/:repoId" element={<RepoView />} />
          <Route path="repos/:repoId/files/:fileId" element={<FileView />} />
        </Route>
      </Routes>
    </BrowserRouter>
  </React.StrictMode>
);
