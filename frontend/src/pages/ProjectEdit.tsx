import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { Steps, Button, Layout, Typography, Space, Spin, message } from 'antd';
import { ArrowLeftOutlined } from '@ant-design/icons';
import apiClient from '../api/client';
import VenueSetup from '../components/Wizard/VenueSetup';
import IPConfig from '../components/Wizard/IPConfig';
import LayoutCanvas from '../components/Canvas/LayoutCanvas';
import ProjectExport from './ProjectExport';

const { Header, Content } = Layout;
const { Title } = Typography;

interface Project {
  id: string;
  name: string;
  venue_id: string;
  created_at: string;
  updated_at: string;
}

interface Entrance {
  id: string;
  wall: string;
  offset_cm: number;
  width_cm: number;
}

interface Obstacle {
  id: string;
  x_cm: number;
  y_cm: number;
  width_cm: number;
  depth_cm: number;
}

interface Circuit {
  id: string;
  wall: string;
  offset_cm: number;
  voltage: number;
  ampere: number;
}

interface VenueData {
  id?: string;
  name?: string;
  dimensions_json: {
    width_cm: number;
    depth_cm: number;
    ceiling_cm: number;
  };
  entrances_json: Entrance[];
  obstacles_json: Obstacle[];
  electrical_json: { circuits: Circuit[] };
}

const STEPS = [
  { title: '環境定義', description: '場地尺寸與入口' },
  { title: '佈置設定', description: 'IP品牌與道具' },
  { title: '生成與調整', description: '拖拉佈局' },
  { title: '輸出功能', description: '匯出檔案' },
];

function ProjectEdit() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [currentStep, setCurrentStep] = useState(0);
  const [project, setProject] = useState<Project | null>(null);
  const [venueData, setVenueData] = useState<VenueData | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchProjectAndVenue = async () => {
      if (!id) return;
      setLoading(true);
      try {
        const projectRes = await apiClient.get<Project>(`/projects/${id}`);
        const projectData = projectRes.data;
        setProject(projectData);

        if (projectData.venue_id) {
          // eslint-disable-next-line @typescript-eslint/no-explicit-any
          const venueRes = await apiClient.get<any>(`/venues/${projectData.venue_id}`);
          const raw = venueRes.data;

          // Normalize: seeded JSON uses height_cm, frontend expects ceiling_cm
          const dims = raw.dimensions_json ?? {};
          const normalizedDims = {
            width_cm: dims.width_cm ?? 1000,
            depth_cm: dims.depth_cm ?? 800,
            ceiling_cm: dims.ceiling_cm ?? dims.height_cm ?? 300,
          };

          // Normalize: seeded JSON has obstacles without 'id' field
          const normalizedObstacles = (raw.obstacles_json ?? []).map(
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            (o: any, i: number) => ({
              id: o.id ?? `obs-${i}`,
              x_cm: o.x_cm ?? 0,
              y_cm: o.y_cm ?? 0,
              width_cm: o.width_cm ?? 50,
              depth_cm: o.depth_cm ?? 50,
            }),
          );

          // Normalize: seeded JSON has circuits as a number and outlets as [{id, x_cm, y_cm}]
          // Frontend expects circuits as Circuit[] with {id, wall, offset_cm, voltage, ampere}
          const elec = raw.electrical_json ?? {};
          let normalizedCircuits: Circuit[] = [];
          if (Array.isArray(elec.circuits)) {
            normalizedCircuits = elec.circuits;
          } else if (Array.isArray(elec.outlets)) {
            const venueW = normalizedDims.width_cm;
            const venueD = normalizedDims.depth_cm;
            const defaultVoltage = elec.voltage ?? 110;
            // eslint-disable-next-line @typescript-eslint/no-explicit-any
            normalizedCircuits = elec.outlets.map((o: any) => {
              // Infer wall from x_cm/y_cm position
              let wall = 'north';
              let offset_cm = o.x_cm ?? 0;
              if (o.x_cm === 0) { wall = 'west'; offset_cm = o.y_cm ?? 0; }
              else if (o.x_cm >= venueW - 10) { wall = 'east'; offset_cm = o.y_cm ?? 0; }
              else if (o.y_cm === 0) { wall = 'north'; offset_cm = o.x_cm ?? 0; }
              else if (o.y_cm >= venueD - 10) { wall = 'south'; offset_cm = o.x_cm ?? 0; }
              return {
                id: String(o.id ?? crypto.randomUUID()),
                wall,
                offset_cm,
                voltage: defaultVoltage,
                ampere: 15,
              };
            });
          }

          const normalized: VenueData = {
            id: raw.id,
            name: raw.name,
            dimensions_json: normalizedDims,
            entrances_json: raw.entrances_json ?? [],
            obstacles_json: normalizedObstacles,
            electrical_json: { circuits: normalizedCircuits },
          };
          setVenueData(normalized);
        }
      } catch {
        message.error('無法載入專案資料');
      } finally {
        setLoading(false);
      }
    };

    fetchProjectAndVenue();
  }, [id]);

  const handleNext = () => {
    setCurrentStep((prev) => Math.min(prev + 1, STEPS.length - 1));
  };

  const handlePrev = () => {
    setCurrentStep((prev) => Math.max(prev - 1, 0));
  };

  const renderStepContent = () => {
    if (!project) return null;

    switch (currentStep) {
      case 0:
        return (
          <VenueSetup
            projectId={project.id}
            venueId={project.venue_id}
            venueData={venueData}
            onVenueUpdate={(data) => setVenueData({ ...venueData, ...data })}
            onNext={handleNext}
          />
        );
      case 1:
        return (
          <IPConfig
            projectId={project.id}
            venueId={project.venue_id}
            venueData={venueData}
            onNext={handleNext}
            onPrev={handlePrev}
          />
        );
      case 2:
        return (
          <LayoutCanvas
            projectId={project.id}
            venueId={project.venue_id}
            venueData={venueData}
            onNext={handleNext}
            onPrev={handlePrev}
          />
        );
      case 3:
        return <ProjectExport projectId={project.id} onPrev={handlePrev} />;
      default:
        return null;
    }
  };

  if (loading) {
    return (
      <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', minHeight: '100vh' }}>
        <Spin size="large" tip="載入專案中..." />
      </div>
    );
  }

  if (!project) {
    return (
      <div style={{ textAlign: 'center', marginTop: 80 }}>
        <Title level={4}>找不到此專案</Title>
        <Button onClick={() => navigate('/')}>返回列表</Button>
      </div>
    );
  }

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Header style={{ background: '#fff', padding: '0 24px', borderBottom: '1px solid #f0f0f0' }}>
        <Space>
          <Button
            icon={<ArrowLeftOutlined />}
            type="text"
            onClick={() => navigate('/')}
          />
          <Title level={4} style={{ margin: 0 }}>
            {project.name}
          </Title>
        </Space>
      </Header>
      <Content style={{ padding: 24 }}>
        <Steps
          current={currentStep}
          items={STEPS}
          style={{ marginBottom: 32 }}
          onChange={(step) => setCurrentStep(step)}
        />
        <div style={{ minHeight: 400 }}>
          {renderStepContent()}
        </div>
      </Content>
    </Layout>
  );
}

export default ProjectEdit;
