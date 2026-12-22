import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  ArrowDown,
  ArrowUp,
  CheckCircle2,
  ExternalLink,
  Eye,
  Globe,
  Image as ImageIcon,
  Monitor,
  Plus,
  RotateCcw,
  Save,
  Smartphone,
  Trash2,
  Upload,
} from 'lucide-react';
import { hotelOwnerApi } from '../../services/api';
import { useAuth } from '../../context/AuthContext';

const SECTION_META = {
  profile: {
    title: 'Hotel Profile & Branding',
    subtitle: 'Manage your hotel display name, tagline, description, logo, and accent colour.',
  },
  banner: {
    title: 'Homepage Banner',
    subtitle: 'Configure the hero banner image, headline, subtitle, and call-to-action button.',
  },
  gallery: {
    title: 'Photo Gallery',
    subtitle: 'Upload JPG, PNG, or WebP images, add image URLs, edit titles, and reorder photos.',
  },
  rooms: {
    title: 'Rooms Content',
    subtitle: 'Edit descriptions, images, room sizes, bed types, and occupancy for existing room types.',
  },
  amenities: {
    title: 'Amenities',
    subtitle: 'Manage hotel amenities, facilities, and highlights shown on your Booking Engine.',
  },
  policies: {
    title: 'Policies',
    subtitle: 'Set check-in/check-out times, cancellation policy, and property rules.',
  },
  contact: {
    title: 'Contact & Location',
    subtitle: 'Update contact phone, email, property address, and location notes.',
  },
  preview: {
    title: 'Preview & Publish',
    subtitle: 'Preview your Booking Engine on desktop or mobile, save draft, or publish live.',
  },
};

const ALLOWED_IMAGE_TYPES = ['image/jpeg', 'image/jpg', 'image/png', 'image/webp'];
const MAX_IMAGE_BYTES = 5 * 1024 * 1024;

function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ''));
    reader.onerror = () => reject(new Error('Failed to read image file.'));
    reader.readAsDataURL(file);
  });
}

export default function BookingEngineCmsSectionPage({ section = 'profile' }) {
  const { selectedPropertyId, hotelAccess } = useAuth();
  const activePropertyId = hotelAccess?.property_id ?? selectedPropertyId ?? null;
  const meta = SECTION_META[section] || SECTION_META.profile;

  const [savedData, setSavedData] = useState(null);
  const [form, setForm] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');
  const [newGalleryUrl, setNewGalleryUrl] = useState('');
  const [newGalleryTitle, setNewGalleryTitle] = useState('');
  const [newAmenity, setNewAmenity] = useState('');
  const [previewDevice, setPreviewDevice] = useState('desktop');

  const loadCms = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await hotelOwnerApi.getBookingEngineSettings();
      setSavedData(data);
      setForm(structuredClone(data));
    } catch (err) {
      setError(err?.message || 'Failed to load Booking Engine CMS settings.');
    } finally {
      setLoading(false);
    }
  }, [activePropertyId]);

  useEffect(() => {
    loadCms();
  }, [loadCms]);

  const handleCancel = () => {
    if (!savedData) return;
    setForm(structuredClone(savedData));
    setError('');
    setSuccessMsg('');
  };

  const uploadImageFile = async (file) => {
    if (!ALLOWED_IMAGE_TYPES.includes(file.type)) {
      throw new Error('Only JPG, PNG, and WebP images are supported.');
    }
    if (file.size > MAX_IMAGE_BYTES) {
      throw new Error('Image file size must be 5 MB or smaller.');
    }
    const base64 = await fileToBase64(file);
    const res = await hotelOwnerApi.uploadBookingEngineMedia({
      filename: file.name,
      contentType: file.type,
      dataBase64: base64,
    });
    return res?.url || '';
  };

  const buildSectionPayload = () => {
    if (!form) return {};
    switch (section) {
      case 'profile':
        return {
          hotel_name_override: form.hotel_name_override || '',
          tagline: form.tagline || '',
          description: form.description || '',
          about_text: form.about_text || '',
          logo_url: form.logo_url || '',
          theme_color: form.theme_color || '#b4882b',
        };
      case 'banner':
        return {
          banner_image_url: form.banner_image_url || '',
          banner_title: form.banner_title || '',
          banner_subtitle: form.banner_subtitle || '',
          banner_cta_text: form.banner_cta_text || 'Book Now',
        };
      case 'gallery':
        return { gallery: form.gallery || [] };
      case 'rooms':
        return { room_content: form.room_content || {} };
      case 'amenities':
        return { amenities: form.amenities || [] };
      case 'policies':
        return {
          check_in_time: form.check_in_time || '2:00 PM',
          check_out_time: form.check_out_time || '12:00 PM',
          cancellation_policy: form.cancellation_policy || '',
          hotel_policies: form.hotel_policies || '',
        };
      case 'contact':
        return {
          contact_phone: form.contact_phone || '',
          contact_email: form.contact_email || '',
          address_override: form.address_override || '',
          location_notes: form.location_notes || '',
        };
      case 'preview':
        return { is_published: Boolean(form.is_published) };
      default:
        return {};
    }
  };

  const handleSave = async (overridePayload = null) => {
    if (!form || saving) return;
    setSaving(true);
    setError('');
    setSuccessMsg('');
    try {
      const payload = overridePayload || buildSectionPayload();
      const updated = await hotelOwnerApi.updateBookingEngineSettings(payload);
      setSavedData(updated);
      setForm(structuredClone(updated));
      setSuccessMsg(`${meta.title} saved successfully.`);
    } catch (err) {
      setError(err?.message || `Failed to save ${meta.title}.`);
    } finally {
      setSaving(false);
    }
  };

  const publicUrl = useMemo(() => {
    const slug = form?.slug || savedData?.slug;
    if (!slug) return '';
    return `${window.location.origin}/?hotel=${encodeURIComponent(slug)}`;
  }, [form?.slug, savedData?.slug]);

  if (loading) {
    return (
      <div className="bg-white border border-gray-200 rounded-xl p-8 text-sm text-gray-500">
        Loading {meta.title}...
      </div>
    );
  }

  if (!form) {
    return (
      <div className="bg-red-50 border border-red-200 rounded-xl p-6 text-sm text-red-700">
        {error || 'Unable to load Booking Engine CMS settings.'}
      </div>
    );
  }

  return (
    <div className="space-y-5 max-w-5xl">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-gray-900 flex items-center gap-2">
            <Globe className="w-5 h-5 text-blue-600" />
            <span>{meta.title}</span>
          </h1>
          <p className="text-xs text-gray-500 mt-0.5">{meta.subtitle}</p>
        </div>

        {section !== 'preview' && (
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleCancel}
              disabled={saving}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              Cancel
            </button>
            <button
              type="button"
              onClick={() => handleSave()}
              disabled={saving || uploading}
              className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold text-white bg-blue-600 hover:bg-blue-700 rounded-lg disabled:opacity-50"
            >
              <Save className="w-3.5 h-3.5" />
              {saving ? 'Saving...' : 'Save'}
            </button>
          </div>
        )}
      </div>

      {error && (
        <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-2.5 rounded-lg text-sm">
          {error}
        </div>
      )}
      {successMsg && (
        <div className="bg-emerald-50 border border-emerald-200 text-emerald-700 px-4 py-2.5 rounded-lg text-sm flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{successMsg}</span>
        </div>
      )}

      {section === 'profile' && (
        <div className="bg-white border border-gray-200 rounded-xl p-6 space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Hotel Display Name</label>
              <input
                type="text"
                value={form.hotel_name_override || ''}
                onChange={(e) => setForm({ ...form, hotel_name_override: e.target.value })}
                className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Tagline</label>
              <input
                type="text"
                value={form.tagline || ''}
                onChange={(e) => setForm({ ...form, tagline: e.target.value })}
                className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Hotel Description</label>
            <textarea
              rows={4}
              value={form.description || ''}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 items-end">
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Logo URL</label>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={form.logo_url || ''}
                  onChange={(e) => setForm({ ...form, logo_url: e.target.value })}
                  placeholder="https://..."
                  className="flex-1 px-3 py-2 border border-gray-300 rounded-lg text-sm"
                />
                <label className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-medium bg-gray-100 hover:bg-gray-200 text-gray-700 rounded-lg cursor-pointer">
                  <Upload className="w-3.5 h-3.5" />
                  Upload
                  <input
                    type="file"
                    accept=".jpg,.jpeg,.png,.webp"
                    className="hidden"
                    onChange={async (e) => {
                      const file = e.target.files?.[0];
                      if (!file) return;
                      setUploading(true);
                      setError('');
                      try {
                        const url = await uploadImageFile(file);
                        setForm((prev) => ({ ...prev, logo_url: url }));
                      } catch (err) {
                        setError(err.message);
                      } finally {
                        setUploading(false);
                      }
                    }}
                  />
                </label>
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Accent Colour</label>
              <div className="flex items-center gap-2">
                <input
                  type="color"
                  value={form.theme_color || '#b4882b'}
                  onChange={(e) => setForm({ ...form, theme_color: e.target.value })}
                  className="h-9 w-12 border border-gray-300 rounded cursor-pointer"
                />
                <input
                  type="text"
                  value={form.theme_color || '#b4882b'}
                  onChange={(e) => setForm({ ...form, theme_color: e.target.value })}
                  className="flex-1 px-3 py-2 border border-gray-300 rounded-lg text-sm font-mono"
                />
              </div>
            </div>
          </div>
        </div>
      )}

      {section === 'banner' && (
        <div className="bg-white border border-gray-200 rounded-xl p-6 space-y-4">
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Banner Image URL</label>
            <div className="flex gap-2">
              <input
                type="text"
                value={form.banner_image_url || ''}
                onChange={(e) => setForm({ ...form, banner_image_url: e.target.value })}
                placeholder="https://..."
                className="flex-1 px-3 py-2 border border-gray-300 rounded-lg text-sm"
              />
              <label className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-medium bg-gray-100 hover:bg-gray-200 text-gray-700 rounded-lg cursor-pointer">
                <Upload className="w-3.5 h-3.5" />
                Upload
                <input
                  type="file"
                  accept=".jpg,.jpeg,.png,.webp"
                  className="hidden"
                  onChange={async (e) => {
                    const file = e.target.files?.[0];
                    if (!file) return;
                    setUploading(true);
                    setError('');
                    try {
                      const url = await uploadImageFile(file);
                      setForm((prev) => ({ ...prev, banner_image_url: url }));
                    } catch (err) {
                      setError(err.message);
                    } finally {
                      setUploading(false);
                    }
                  }}
                />
              </label>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Banner Title</label>
              <input
                type="text"
                value={form.banner_title || ''}
                onChange={(e) => setForm({ ...form, banner_title: e.target.value })}
                className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">CTA Label</label>
              <input
                type="text"
                value={form.banner_cta_text || ''}
                onChange={(e) => setForm({ ...form, banner_cta_text: e.target.value })}
                className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Banner Subtitle</label>
            <input
              type="text"
              value={form.banner_subtitle || ''}
              onChange={(e) => setForm({ ...form, banner_subtitle: e.target.value })}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            />
          </div>
        </div>
      )}

      {section === 'gallery' && (
        <div className="bg-white border border-gray-200 rounded-xl p-6 space-y-4">
          <div className="flex flex-wrap gap-2 items-end">
            <div className="flex-1 min-w-[200px]">
              <label className="block text-xs font-medium text-gray-700 mb-1">Image URL</label>
              <input
                type="text"
                value={newGalleryUrl}
                onChange={(e) => setNewGalleryUrl(e.target.value)}
                placeholder="https://..."
                className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
              />
            </div>
            <div className="w-48">
              <label className="block text-xs font-medium text-gray-700 mb-1">Title</label>
              <input
                type="text"
                value={newGalleryTitle}
                onChange={(e) => setNewGalleryTitle(e.target.value)}
                placeholder="e.g. Poolside View"
                className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
              />
            </div>
            <button
              type="button"
              onClick={() => {
                if (!newGalleryUrl.trim()) return;
                const next = [
                  ...(form.gallery || []),
                  {
                    id: `img-${Date.now()}`,
                    url: newGalleryUrl.trim(),
                    title: newGalleryTitle.trim(),
                    category: 'Property',
                  },
                ];
                setForm({ ...form, gallery: next });
                setNewGalleryUrl('');
                setNewGalleryTitle('');
              }}
              className="inline-flex items-center gap-1 px-3 py-2 text-xs font-semibold bg-blue-600 text-white rounded-lg hover:bg-blue-700"
            >
              <Plus className="w-3.5 h-3.5" />
              Add URL
            </button>
            <label className="inline-flex items-center gap-1.5 px-3 py-2 text-xs font-medium bg-gray-100 hover:bg-gray-200 text-gray-700 rounded-lg cursor-pointer">
              <Upload className="w-3.5 h-3.5" />
              Upload Image
              <input
                type="file"
                accept=".jpg,.jpeg,.png,.webp"
                className="hidden"
                onChange={async (e) => {
                  const file = e.target.files?.[0];
                  if (!file) return;
                  setUploading(true);
                  setError('');
                  try {
                    const url = await uploadImageFile(file);
                    setForm((prev) => ({
                      ...prev,
                      gallery: [
                        ...(prev.gallery || []),
                        { id: `img-${Date.now()}`, url, title: file.name, category: 'Property' },
                      ],
                    }));
                  } catch (err) {
                    setError(err.message);
                  } finally {
                    setUploading(false);
                  }
                }}
              />
            </label>
          </div>

          {(form.gallery || []).length === 0 ? (
            <div className="text-center py-8 text-sm text-gray-500 border border-dashed border-gray-300 rounded-lg">
              No gallery images yet. Upload an image or add a URL above.
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {(form.gallery || []).map((item, idx) => (
                <div key={item.id || idx} className="border border-gray-200 rounded-lg p-3 flex gap-3 items-center">
                  <img
                    src={item.url}
                    alt={item.title || 'Gallery'}
                    className="w-20 h-16 object-cover rounded bg-gray-100 shrink-0"
                  />
                  <div className="flex-1 min-w-0 space-y-1.5">
                    <input
                      type="text"
                      value={item.title || ''}
                      onChange={(e) => {
                        const next = [...(form.gallery || [])];
                        next[idx] = { ...item, title: e.target.value };
                        setForm({ ...form, gallery: next });
                      }}
                      placeholder="Image title"
                      className="w-full px-2.5 py-1 border border-gray-300 rounded text-xs"
                    />
                    <div className="flex items-center gap-1">
                      <button
                        type="button"
                        disabled={idx === 0}
                        onClick={() => {
                          const next = [...(form.gallery || [])];
                          [next[idx - 1], next[idx]] = [next[idx], next[idx - 1]];
                          setForm({ ...form, gallery: next });
                        }}
                        className="p-1 text-gray-500 hover:text-gray-800 disabled:opacity-30"
                        title="Move Up"
                      >
                        <ArrowUp className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        disabled={idx === (form.gallery || []).length - 1}
                        onClick={() => {
                          const next = [...(form.gallery || [])];
                          [next[idx], next[idx + 1]] = [next[idx + 1], next[idx]];
                          setForm({ ...form, gallery: next });
                        }}
                        className="p-1 text-gray-500 hover:text-gray-800 disabled:opacity-30"
                        title="Move Down"
                      >
                        <ArrowDown className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          const next = (form.gallery || []).filter((_, i) => i !== idx);
                          setForm({ ...form, gallery: next });
                        }}
                        className="p-1 text-red-500 hover:text-red-700 ml-auto"
                        title="Remove"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {section === 'rooms' && (
        <div className="space-y-4">
          {Object.entries(form.room_content || {}).map(([rtId, rc]) => (
            <div key={rtId} className="bg-white border border-gray-200 rounded-xl p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-gray-900">
                  {rc.room_name} <span className="text-xs font-normal text-gray-500">({rc.room_code})</span>
                </h3>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">Room Size</label>
                  <input
                    type="text"
                    value={rc.size || ''}
                    onChange={(e) =>
                      setForm({
                        ...form,
                        room_content: {
                          ...form.room_content,
                          [rtId]: { ...rc, size: e.target.value },
                        },
                      })
                    }
                    placeholder="e.g. 320 sq.ft"
                    className="w-full px-3 py-1.5 border border-gray-300 rounded-lg text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">Bed Type</label>
                  <input
                    type="text"
                    value={rc.bed_type || ''}
                    onChange={(e) =>
                      setForm({
                        ...form,
                        room_content: {
                          ...form.room_content,
                          [rtId]: { ...rc, bed_type: e.target.value },
                        },
                      })
                    }
                    placeholder="e.g. King Bed"
                    className="w-full px-3 py-1.5 border border-gray-300 rounded-lg text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-700 mb-1">Max Adults</label>
                  <input
                    type="number"
                    min={1}
                    max={20}
                    value={rc.max_adults ?? 2}
                    onChange={(e) =>
                      setForm({
                        ...form,
                        room_content: {
                          ...form.room_content,
                          [rtId]: { ...rc, max_adults: Number(e.target.value) || 1 },
                        },
                      })
                    }
                    className="w-full px-3 py-1.5 border border-gray-300 rounded-lg text-sm"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Room Image URL</label>
                <input
                  type="text"
                  value={rc.image_url || ''}
                  onChange={(e) =>
                    setForm({
                      ...form,
                      room_content: {
                        ...form.room_content,
                        [rtId]: { ...rc, image_url: e.target.value },
                      },
                    })
                  }
                  className="w-full px-3 py-1.5 border border-gray-300 rounded-lg text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-700 mb-1">Room Description</label>
                <textarea
                  rows={2}
                  value={rc.description || ''}
                  onChange={(e) =>
                    setForm({
                      ...form,
                      room_content: {
                        ...form.room_content,
                        [rtId]: { ...rc, description: e.target.value },
                      },
                    })
                  }
                  className="w-full px-3 py-1.5 border border-gray-300 rounded-lg text-sm"
                />
              </div>
            </div>
          ))}
        </div>
      )}

      {section === 'amenities' && (
        <div className="bg-white border border-gray-200 rounded-xl p-6 space-y-4">
          <div className="flex gap-2">
            <input
              type="text"
              value={newAmenity}
              onChange={(e) => setNewAmenity(e.target.value)}
              placeholder="Add amenity (e.g. Free Wi-Fi, Swimming Pool)"
              className="flex-1 px-3 py-2 border border-gray-300 rounded-lg text-sm"
            />
            <button
              type="button"
              onClick={() => {
                const val = newAmenity.trim();
                if (!val) return;
                setForm({ ...form, amenities: [...(form.amenities || []), val] });
                setNewAmenity('');
              }}
              className="inline-flex items-center gap-1 px-4 py-2 text-xs font-semibold bg-blue-600 text-white rounded-lg hover:bg-blue-700"
            >
              <Plus className="w-3.5 h-3.5" />
              Add
            </button>
          </div>
          <div className="flex flex-wrap gap-2">
            {(form.amenities || []).map((am, idx) => (
              <span
                key={`${am}-${idx}`}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-gray-100 text-gray-800 text-xs font-medium"
              >
                {am}
                <button
                  type="button"
                  onClick={() =>
                    setForm({
                      ...form,
                      amenities: (form.amenities || []).filter((_, i) => i !== idx),
                    })
                  }
                  className="text-gray-400 hover:text-red-600"
                >
                  ×
                </button>
              </span>
            ))}
          </div>
        </div>
      )}

      {section === 'policies' && (
        <div className="bg-white border border-gray-200 rounded-xl p-6 space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Check-in Time</label>
              <input
                type="text"
                value={form.check_in_time || ''}
                onChange={(e) => setForm({ ...form, check_in_time: e.target.value })}
                className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Check-out Time</label>
              <input
                type="text"
                value={form.check_out_time || ''}
                onChange={(e) => setForm({ ...form, check_out_time: e.target.value })}
                className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
              />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Cancellation Policy</label>
            <textarea
              rows={3}
              value={form.cancellation_policy || ''}
              onChange={(e) => setForm({ ...form, cancellation_policy: e.target.value })}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Property Rules</label>
            <textarea
              rows={3}
              value={form.hotel_policies || ''}
              onChange={(e) => setForm({ ...form, hotel_policies: e.target.value })}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            />
          </div>
        </div>
      )}

      {section === 'contact' && (
        <div className="bg-white border border-gray-200 rounded-xl p-6 space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Contact Phone</label>
              <input
                type="text"
                value={form.contact_phone || ''}
                onChange={(e) => setForm({ ...form, contact_phone: e.target.value })}
                className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-700 mb-1">Contact Email</label>
              <input
                type="email"
                value={form.contact_email || ''}
                onChange={(e) => setForm({ ...form, contact_email: e.target.value })}
                className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
              />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Property Address</label>
            <input
              type="text"
              value={form.address_override || ''}
              onChange={(e) => setForm({ ...form, address_override: e.target.value })}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-gray-700 mb-1">Location Information</label>
            <textarea
              rows={3}
              value={form.location_notes || ''}
              onChange={(e) => setForm({ ...form, location_notes: e.target.value })}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            />
          </div>
        </div>
      )}

      {section === 'preview' && (
        <div className="space-y-4">
          <div className="bg-white border border-gray-200 rounded-xl p-5 flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <span
                className={`px-2.5 py-1 rounded-full text-xs font-semibold ${
                  form.is_published
                    ? 'bg-emerald-100 text-emerald-800'
                    : 'bg-amber-100 text-amber-800'
                }`}
              >
                {form.is_published ? 'Published' : 'Draft'}
              </span>
              {publicUrl && (
                <a
                  href={publicUrl}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:underline"
                >
                  Open Public Booking Engine
                  <ExternalLink className="w-3.5 h-3.5" />
                </a>
              )}
            </div>

            <div className="flex items-center gap-2">
              <div className="inline-flex border border-gray-200 rounded-lg p-0.5 bg-gray-50">
                <button
                  type="button"
                  onClick={() => setPreviewDevice('desktop')}
                  className={`inline-flex items-center gap-1 px-2.5 py-1 text-xs rounded-md ${
                    previewDevice === 'desktop' ? 'bg-white shadow-sm font-semibold text-gray-900' : 'text-gray-500'
                  }`}
                >
                  <Monitor className="w-3.5 h-3.5" />
                  Desktop
                </button>
                <button
                  type="button"
                  onClick={() => setPreviewDevice('mobile')}
                  className={`inline-flex items-center gap-1 px-2.5 py-1 text-xs rounded-md ${
                    previewDevice === 'mobile' ? 'bg-white shadow-sm font-semibold text-gray-900' : 'text-gray-500'
                  }`}
                >
                  <Smartphone className="w-3.5 h-3.5" />
                  Mobile
                </button>
              </div>
              <button
                type="button"
                disabled={saving}
                onClick={() => handleSave({ is_published: false })}
                className="px-3.5 py-2 text-xs font-medium text-gray-700 bg-white border border-gray-300 rounded-lg hover:bg-gray-50"
              >
                Save Draft
              </button>
              <button
                type="button"
                disabled={saving}
                onClick={() => handleSave({ is_published: true })}
                className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold text-white bg-emerald-600 hover:bg-emerald-700 rounded-lg"
              >
                <Eye className="w-3.5 h-3.5" />
                Publish
              </button>
            </div>
          </div>

          <div className="bg-gray-100 border border-gray-200 rounded-xl p-4 flex justify-center">
            <div
              className={`bg-white border border-gray-300 rounded-lg overflow-hidden shadow-sm transition-all ${
                previewDevice === 'mobile' ? 'w-[375px]' : 'w-full'
              }`}
            >
              <div className="p-5 border-b border-gray-200 flex items-center gap-3" style={{ borderTop: `4px solid ${form.theme_color || '#b4882b'}` }}>
                {form.logo_url ? (
                  <img src={form.logo_url} alt="Logo" className="h-10 w-10 object-contain rounded" />
                ) : (
                  <ImageIcon className="h-8 w-8 text-gray-400" />
                )}
                <div>
                  <div className="font-bold text-gray-900">{form.hotel_name_override || form.property_name}</div>
                  {form.tagline && <div className="text-xs text-gray-500">{form.tagline}</div>}
                </div>
              </div>
              {form.banner_image_url && (
                <div className="relative h-44 bg-gray-900">
                  <img src={form.banner_image_url} alt="Banner" className="w-full h-full object-cover opacity-80" />
                  <div className="absolute inset-0 flex flex-col justify-end p-4 text-white bg-gradient-to-t from-black/70 to-transparent">
                    <div className="text-lg font-bold">{form.banner_title || form.property_name}</div>
                    {form.banner_subtitle && <div className="text-xs opacity-90">{form.banner_subtitle}</div>}
                  </div>
                </div>
              )}
              <div className="p-5 space-y-3 text-xs text-gray-600">
                {form.description && <p>{form.description}</p>}
                <div className="flex flex-wrap gap-1.5">
                  {(form.amenities || []).map((a, i) => (
                    <span key={i} className="px-2 py-0.5 bg-gray-100 rounded text-gray-700">{a}</span>
                  ))}
                </div>
                <div className="pt-2 border-t border-gray-100 text-[11px] text-gray-500">
                  Check-in: {form.check_in_time} · Check-out: {form.check_out_time} · {form.contact_phone || 'No phone'}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
