import { Routes, Route } from 'react-router-dom';
import { ConfigProvider } from 'antd';
import zhTW from 'antd/locale/zh_TW';
import ProjectList from './pages/ProjectList';
import ProjectCreate from './pages/ProjectCreate';
import ProjectEdit from './pages/ProjectEdit';
import PropList from './pages/PropList';
import VenueList from './pages/VenueList';

function App() {
  return (
    <ConfigProvider locale={zhTW}>
      <Routes>
        <Route path="/" element={<ProjectList />} />
        <Route path="/project/new" element={<ProjectCreate />} />
        <Route path="/project/:id" element={<ProjectEdit />} />
        <Route path="/props" element={<PropList />} />
        <Route path="/venues" element={<VenueList />} />
      </Routes>
    </ConfigProvider>
  );
}

export default App;
