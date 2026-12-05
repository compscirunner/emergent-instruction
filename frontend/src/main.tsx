import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router";
import { Home } from "./routes/Home";
import { Join } from "./routes/Join";
import { Presenter } from "./routes/Presenter";
import { Projection } from "./routes/Projection";
import { Student } from "./routes/Student";
import "./styles.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/join" element={<Join />} />
        <Route path="/s/:roomId" element={<Student />} />
        <Route path="/teach/:roomId" element={<Presenter />} />
        <Route path="/p/:roomId" element={<Projection />} />
        <Route path="*" element={<Home />} />
      </Routes>
    </BrowserRouter>
  </StrictMode>,
);
