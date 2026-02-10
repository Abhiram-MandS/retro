import { BrowserRouter, Routes, Route } from "react-router-dom";
import CreateBoard from "@/components/CreateBoard";
import RetroBoard from "@/components/RetroBoard";

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<CreateBoard />} />
        <Route path="/:slug" element={<RetroBoard />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
