import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { Form, Input, Button, Card, Typography, Select, Divider, message } from 'antd';
import apiClient from '../api/client';

const { Title, Text } = Typography;

interface Venue {
  id: string;
  name: string;
  dimensions_json: {
    width_cm: number;
    depth_cm: number;
    ceiling_cm: number;
  };
}

interface CreateProjectForm {
  name: string;
  venue_name: string;
  venue_width: number;
  venue_depth: number;
  venue_ceiling: number;
}

function ProjectCreate() {
  const navigate = useNavigate();
  const [form] = Form.useForm<CreateProjectForm>();
  const [loading, setLoading] = useState(false);
  const [venues, setVenues] = useState<Venue[]>([]);
  const [venuesLoading, setVenuesLoading] = useState(false);
  const [selectedVenueId, setSelectedVenueId] = useState<string | null>(null);

  useEffect(() => {
    const fetchVenues = async () => {
      setVenuesLoading(true);
      try {
        const response = await apiClient.get<Venue[]>('/venues');
        setVenues(response.data);
      } catch {
        // Silently fail - user can still create a new venue
      } finally {
        setVenuesLoading(false);
      }
    };
    fetchVenues();
  }, []);

  const handleVenueSelect = (venueId: string) => {
    setSelectedVenueId(venueId);
    const venue = venues.find((v) => v.id === venueId);
    if (venue) {
      form.setFieldsValue({
        venue_name: venue.name,
        venue_width: venue.dimensions_json.width_cm / 100,
        venue_depth: venue.dimensions_json.depth_cm / 100,
        venue_ceiling: venue.dimensions_json.ceiling_cm / 100,
      });
    }
  };

  const handleClearVenueSelection = () => {
    setSelectedVenueId(null);
    form.setFieldsValue({
      venue_name: undefined,
      venue_width: undefined,
      venue_depth: undefined,
      venue_ceiling: undefined,
    });
  };

  const onFinish = async (values: CreateProjectForm) => {
    setLoading(true);
    try {
      let venueId = selectedVenueId;

      if (!venueId) {
        const venueResponse = await apiClient.post<Venue>('/venues', {
          name: values.venue_name,
          dimensions_json: {
            width_cm: values.venue_width * 100,
            depth_cm: values.venue_depth * 100,
            ceiling_cm: values.venue_ceiling * 100,
          },
        });
        venueId = venueResponse.data.id;
      }

      const projectResponse = await apiClient.post<{ id: string }>('/projects', {
        name: values.name,
        venue_id: venueId,
      });

      message.success('專案建立成功');
      navigate(`/project/${projectResponse.data.id}`);
    } catch {
      message.error('建立專案失敗');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ maxWidth: 600, margin: '40px auto', padding: '0 24px' }}>
      <Title level={2}>新建佈置專案</Title>
      <Card>
        <Form form={form} layout="vertical" onFinish={onFinish}>
          <Form.Item
            label="專案名稱"
            name="name"
            rules={[{ required: true, message: '請輸入專案名稱' }]}
          >
            <Input placeholder="例：2025 駁二 Miffy 快閃店" />
          </Form.Item>

          <Divider />

          {venues.length > 0 && (
            <>
              <Text strong>或選擇現有場地</Text>
              <div style={{ marginTop: 8, marginBottom: 16 }}>
                <Select
                  placeholder="選擇現有場地"
                  loading={venuesLoading}
                  allowClear
                  style={{ width: '100%' }}
                  value={selectedVenueId ?? undefined}
                  onChange={(value) => {
                    if (value) {
                      handleVenueSelect(value);
                    } else {
                      handleClearVenueSelection();
                    }
                  }}
                  options={venues.map((v) => ({
                    label: v.name,
                    value: v.id,
                  }))}
                />
              </div>
              <Divider plain>或建立新場地</Divider>
            </>
          )}

          <Form.Item
            label="場地名稱"
            name="venue_name"
            rules={[{ required: true, message: '請輸入場地名稱' }]}
          >
            <Input
              placeholder="例：駁二大義倉庫 C9-1"
              disabled={selectedVenueId !== null}
            />
          </Form.Item>

          <Form.Item
            label="場地寬度 (公尺)"
            name="venue_width"
            rules={[{ required: true, message: '請輸入寬度' }]}
          >
            <Input
              type="number"
              min={1}
              step={0.1}
              disabled={selectedVenueId !== null}
            />
          </Form.Item>

          <Form.Item
            label="場地深度 (公尺)"
            name="venue_depth"
            rules={[{ required: true, message: '請輸入深度' }]}
          >
            <Input
              type="number"
              min={1}
              step={0.1}
              disabled={selectedVenueId !== null}
            />
          </Form.Item>

          <Form.Item
            label="天花板高度 (公尺)"
            name="venue_ceiling"
            rules={[{ required: true, message: '請輸入天花板高度' }]}
          >
            <Input
              type="number"
              min={1}
              step={0.1}
              disabled={selectedVenueId !== null}
            />
          </Form.Item>

          <Form.Item>
            <Button type="primary" htmlType="submit" loading={loading} block>
              建立專案
            </Button>
          </Form.Item>

          <Form.Item>
            <Button block onClick={() => navigate('/')}>
              返回列表
            </Button>
          </Form.Item>
        </Form>
      </Card>
    </div>
  );
}

export default ProjectCreate;
