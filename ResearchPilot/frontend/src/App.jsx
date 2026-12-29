import { BrowserRouter, Routes, Route } from 'react-router-dom';
import Layout from './components/layout/Layout';
import ResearchInput from './pages/ResearchInput';
import TaskBoard from './pages/TaskBoard';

// Define client-side routes for the input form and agent task board
function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Layout />}>
          <Route index element={<ResearchInput />} />
          <Route path="tasks" element={<TaskBoard />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

export default App;
