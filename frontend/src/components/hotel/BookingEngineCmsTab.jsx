import { useCallback, useEffect, useState } from 'react';
import {
  ArrowDown,
  ArrowUp,
  CheckCircle2,
  ExternalLink,
  Image as ImageIcon,
  Monitor,
  Plus,
  Save,
  Smartphone,
  Trash2,
  Upload,
} from 'lucide-react';
import { hotelOwnerApi } from '../../services/api';

const BOOKING_ENGINE_BASE_URL =
  (import.meta.env.VITE_BOOKING_ENGINE_URL || '').replace(/\/$/, '') || 'http://localhost:5174';

export default function BookingEngineCmsTab({ selectedPropertyId, readOnly }) {
  const [cms, setCms] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [uploadingKey, setUploadingKey] = useState('');
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');
  const [amenityInput, setAmenityInput] = useState('');
  const [galleryUrlInput, setGalleryUrlInput] = useState('');
  const [galleryTitleInput, setGalleryTitleInput] = useState('');
  const [previewMode, setPreviewMode] = useState('desktop');

  const loadSettings = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await hotelOwnerApi.getBookingEngineSettings();
      setCms(data);
    } catch (err) {
      setError(err?.message || 'Failed to load Booking Engine website settings.');
    } finally {
      setLoading(false);
    }
  }, [selectedPropertyId]);

  useEffect(() => {
    loadSettings();
  }, [loadSettings]);

  const updateField = (field, value) => {
    setCms((prev) => (prev ? { ...prev, [field]: value } : prev));
  };

  const updateRoomField = (roomId, field, value) => {
    setCms((prev) => {
      if (!prev) return prev;
      const prevRooms = prev.room_content || {};
      const curr = prevRooms[roomId] || {};
      return {
        ...prev,
        room_content: {
          ...prevRooms,
          [roomId]: { ...curr, [field]: value },
        },
      };
    });
  };

  const handleUpload = async (key, file, onUrl) => {
    if (!file || uploadingKey) return;
    setUploadingKey(key);
    setError('');
    try {
      const res = await hotelOwnerApi.uploadBookingEngineMedia(file);
      onUrl(res.url);
    } catch (err) {
      setError(err?.message || 'Image upload failed.');
    } finally {
      setUploadingKey('');
    }
  };

  const handleSave = async (e) => {
    e.preventDefault();
    if (!cms || saving || readOnly) return;
    setSaving(true);
    setError('');
    setSuccessMsg('');
    try {
      const updated = await hotelOwnerApi.updateBookingEngineSettings({
        hotel_name_override: cms.hotel_name_override,
        tagline: cms.tagline,
        description: cms.description,
        about_text: cms.about_text,
        logo_url: cms.logo_url,
        banner_image_url: cms.banner_image_url,
        banner_title: cms.banner_title,
        banner_subtitle: cms.banner_subtitle,
        banner_cta_text: cms.banner_cta_text,
        gallery: cms.gallery,
        amenities: cms.amenities,
        room_content: cms.room_content,
        contact_phone: cms.contact_phone,
        contact_email: cms.contact_email,
        address_override: cms.address_override,
        location_notes: cms.location_notes,
        check_in_time: cms.check_in_time,
        check_out_time: cms.check_out_time,
        cancellation_policy: cms.cancellation_policy,
        hotel_policies: cms.hotel_policies,
        theme_color: cms.theme_color,
        is_published: cms.is_published,
      });
      setCms(updated);
      setSuccessMsg(
        updated.is_published
          ? 'Booking Engine website settings saved and published.'
          : 'Booking Engine draft saved (unpublished).'
      );
    } catch (err) {
      setError(err?.message || 'Failed to save Booking Engine settings.');
    } finally {
      setSaving(false);
    }
  };

  const moveGalleryItem = (idx, dir) => {
    setCms((prev) => {
      if (!prev) return prev;
      const arr = [...(prev.gallery || [])];
      const target = idx + dir;
      if (target < 0 || target >= arr.length) return prev;
      [arr[idx], arr[target]] = [arr[target], arr[idx]];
      return { ...prev, gallery: arr };
    });
  };

  if (loading) {
    return (
      <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-xs text-slate-500">
        Loading Booking Engine website settings...
      </div>
    );
  }

  if (!cms) {
    return (
      <div className="rounded-lg bg-red-50 border border-red-200 px-4 py-3 text-xs text-red-700">
        {error || 'Unable to load Booking Engine CMS settings.'}
      </div>
    );
  }

  const publicUrl = cms.slug ? `${BOOKING_ENGINE_BASE_URL}/${cms.slug}` : BOOKING_ENGINE_BASE_URL;
  const roomEntries = Object.entries(cms.room_content || {});

  return (
    <form onSubmit={handleSave} className="space-y-6">
      {!cms.table_ready && (
        <div className="rounded-lg bg-amber-50 border border-amber-200 px-4 py-2.5 text-xs font-medium text-amber-800">
          Database migration <code>20261220_booking_engine_cms.sql</code> is pending approval. Previewing defaults; saving requires executing the migration.
        </div>
      )}

      {error && (
        <div className="rounded-lg bg-red-50 border border-red-200 px-4 py-2.5 text-xs font-medium text-red-700">
          {error}
        </div>
      )}

      {successMsg && (
        <div className="rounded-lg bg-emerald-50 border border-emerald-200 px-4 py-2.5 text-xs font-medium text-emerald-700 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{successMsg}</span>
        </div>
      )}

      {/* Save / Publish & Public Link Bar */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <label className="inline-flex items-center gap-2 text-xs font-semibold text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              disabled={readOnly}
              checked={Boolean(cms.is_published)}
              onChange={(e) => updateField('is_published', e.target.checked)}
              className="rounded border-slate-300 text-[#0E63C6]"
            />
            Publish changes to public Booking Engine
          </label>
          <span
            className={`px-2 py-0.5 rounded text-[11px] font-semibold ${
              cms.is_published ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-700'
            }`}
          >
            {cms.is_published ? 'Published' : 'Draft'}
          </span>
        </div>

        <div className="flex items-center gap-2">
          <a
            href={publicUrl}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <ExternalLink className="w-3.5 h-3.5" />
            Open Public Website
          </a>
          {!readOnly && (
            <button
              type="submit"
              disabled={saving}
              className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-lg bg-[#0E63C6] hover:bg-[#0B4FA0] disabled:opacity-50 text-white text-xs font-semibold cursor-pointer"
            >
              <Save className="w-3.5 h-3.5" />
              {saving ? 'Saving...' : 'Save'}
            </button>
          )}
        </div>
      </div>

      {/* 1. Hotel Profile & Appearance */}
      <section className="bg-white rounded-xl border border-slate-200 p-5 space-y-4">
        <h2 className="text-sm font-bold text-slate-900">1. Hotel Profile &amp; Branding</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">Display Name</label>
            <input
              type="text"
              disabled={readOnly}
              value={cms.hotel_name_override || ''}
              onChange={(e) => updateField('hotel_name_override', e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-slate-200 text-xs"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">Tagline</label>
            <input
              type="text"
              disabled={readOnly}
              value={cms.tagline || ''}
              onChange={(e) => updateField('tagline', e.target.value)}
              placeholder="e.g. Boutique Coastal Retreat"
              className="w-full px-3 py-2 rounded-lg border border-slate-200 text-xs"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">Logo URL / Upload</label>
            <div className="flex items-center gap-2">
              <input
                type="text"
                disabled={readOnly}
                value={cms.logo_url || ''}
                onChange={(e) => updateField('logo_url', e.target.value)}
                placeholder="https://... or upload"
                className="flex-1 px-3 py-2 rounded-lg border border-slate-200 text-xs"
              />
              {!readOnly && (
                <label className="inline-flex items-center gap-1 px-3 py-2 rounded-lg border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer">
                  <Upload className="w-3.5 h-3.5" />
                  {uploadingKey === 'logo' ? '...' : 'Upload'}
                  <input
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    className="hidden"
                    onChange={(e) =>
                      handleUpload('logo', e.target.files?.[0], (url) => updateField('logo_url', url))
                    }
                  />
                </label>
              )}
            </div>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">Accent Theme Color</label>
            <div className="flex items-center gap-2">
              <input
                type="color"
                disabled={readOnly}
                value={cms.theme_color || '#b4882b'}
                onChange={(e) => updateField('theme_color', e.target.value)}
                className="h-9 w-12 rounded border border-slate-200 cursor-pointer"
              />
              <input
                type="text"
                disabled={readOnly}
                value={cms.theme_color || '#b4882b'}
                onChange={(e) => updateField('theme_color', e.target.value)}
                className="w-32 px-3 py-2 rounded-lg border border-slate-200 text-xs font-mono"
              />
            </div>
          </div>
          <div className="md:col-span-2">
            <label className="block text-xs font-semibold text-slate-600 mb-1">Property Description</label>
            <textarea
              rows={3}
              disabled={readOnly}
              value={cms.description || ''}
              onChange={(e) => updateField('description', e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-slate-200 text-xs"
            />
          </div>
        </div>
      </section>

      {/* 2. Homepage Banner */}
      <section className="bg-white rounded-xl border border-slate-200 p-5 space-y-4">
        <h2 className="text-sm font-bold text-slate-900">2. Homepage Banner</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="md:col-span-2">
            <label className="block text-xs font-semibold text-slate-600 mb-1">Banner Image</label>
            <div className="flex items-center gap-2">
              <input
                type="text"
                disabled={readOnly}
                value={cms.banner_image_url || ''}
                onChange={(e) => updateField('banner_image_url', e.target.value)}
                placeholder="https://... or upload"
                className="flex-1 px-3 py-2 rounded-lg border border-slate-200 text-xs"
              />
              {!readOnly && (
                <label className="inline-flex items-center gap-1 px-3 py-2 rounded-lg border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer">
                  <Upload className="w-3.5 h-3.5" />
                  {uploadingKey === 'banner' ? '...' : 'Upload'}
                  <input
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    className="hidden"
                    onChange={(e) =>
                      handleUpload('banner', e.target.files?.[0], (url) =>
                        updateField('banner_image_url', url)
                      )
                    }
                  />
                </label>
              )}
            </div>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">Banner Title</label>
            <input
              type="text"
              disabled={readOnly}
              value={cms.banner_title || ''}
              onChange={(e) => updateField('banner_title', e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-slate-200 text-xs"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">Call-to-Action Label</label>
            <input
              type="text"
              disabled={readOnly}
              value={cms.banner_cta_text || ''}
              onChange={(e) => updateField('banner_cta_text', e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-slate-200 text-xs"
            />
          </div>
        </div>
      </section>

      {/* 3. Photo Gallery */}
      <section className="bg-white rounded-xl border border-slate-200 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-bold text-slate-900">3. Photo Gallery</h2>
          {!readOnly && (
            <label className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-xs font-semibold text-slate-700 cursor-pointer">
              <Upload className="w-3.5 h-3.5" />
              {uploadingKey === 'gallery' ? 'Uploading...' : 'Upload Photo'}
              <input
                type="file"
                accept="image/png,image/jpeg,image/webp"
                className="hidden"
                onChange={(e) =>
                  handleUpload('gallery', e.target.files?.[0], (url) =>
                    setCms((prev) => ({
                      ...prev,
                      gallery: [
                        ...(prev.gallery || []),
                        { id: `img-${Date.now()}`, url, title: 'Property Photo', category: 'Property' },
                      ],
                    }))
                  )
                }
              />
            </label>
          )}
        </div>

        {!readOnly && (
          <div className="flex flex-wrap gap-2">
            <input
              type="text"
              value={galleryUrlInput}
              onChange={(e) => setGalleryUrlInput(e.target.value)}
              placeholder="Paste image URL"
              className="flex-1 min-w-[200px] px-3 py-1.5 rounded-lg border border-slate-200 text-xs"
            />
            <input
              type="text"
              value={galleryTitleInput}
              onChange={(e) => setGalleryTitleInput(e.target.value)}
              placeholder="Photo title"
              className="w-44 px-3 py-1.5 rounded-lg border border-slate-200 text-xs"
            />
            <button
              type="button"
              onClick={() => {
                const u = galleryUrlInput.trim();
                if (!u) return;
                setCms((prev) => ({
                  ...prev,
                  gallery: [
                    ...(prev.gallery || []),
                    {
                      id: `img-${Date.now()}`,
                      url: u,
                      title: galleryTitleInput.trim() || 'Property Photo',
                      category: 'Property',
                    },
                  ],
                }));
                setGalleryUrlInput('');
                setGalleryTitleInput('');
              }}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" /> Add URL
            </button>
          </div>
        )}

        {(cms.gallery || []).length === 0 ? (
          <div className="text-xs text-slate-500 py-4 text-center border border-dashed border-slate-200 rounded-lg">
            No custom gallery photos yet. Public website uses default gallery until photos are added.
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {cms.gallery.map((img, idx) => (
              <div key={img.id || idx} className="border border-slate-200 rounded-lg overflow-hidden bg-slate-50">
                <div className="h-32 bg-slate-200 flex items-center justify-center overflow-hidden">
                  <img src={img.url} alt={img.title} className="w-full h-full object-cover" />
                </div>
                <div className="p-2.5 space-y-2">
                  <input
                    type="text"
                    disabled={readOnly}
                    value={img.title || ''}
                    onChange={(e) => {
                      const next = [...cms.gallery];
                      next[idx] = { ...next[idx], title: e.target.value };
                      updateField('gallery', next);
                    }}
                    className="w-full px-2 py-1 rounded border border-slate-200 bg-white text-xs"
                  />
                  {!readOnly && (
                    <div className="flex items-center justify-between">
                      <div className="flex gap-1">
                        <button
                          type="button"
                          onClick={() => moveGalleryItem(idx, -1)}
                          className="p-1 rounded border border-slate-200 bg-white hover:bg-slate-100 cursor-pointer"
                          title="Move up"
                        >
                          <ArrowUp className="w-3 h-3" />
                        </button>
                        <button
                          type="button"
                          onClick={() => moveGalleryItem(idx, 1)}
                          className="p-1 rounded border border-slate-200 bg-white hover:bg-slate-100 cursor-pointer"
                          title="Move down"
                        >
                          <ArrowDown className="w-3 h-3" />
                        </button>
                      </div>
                      <button
                        type="button"
                        onClick={() =>
                          updateField(
                            'gallery',
                            cms.gallery.filter((_, i) => i !== idx)
                          )
                        }
                        className="inline-flex items-center gap-1 text-xs text-red-600 hover:text-red-700 cursor-pointer"
                      >
                        <Trash2 className="w-3.5 h-3.5" /> Remove
                      </button>
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* 4. Rooms Management (linked to existing RoomTypes) */}
      <section className="bg-white rounded-xl border border-slate-200 p-5 space-y-4">
        <h2 className="text-sm font-bold text-slate-900">4. Rooms Content (Linked to Existing Room Types)</h2>
        {roomEntries.length === 0 ? (
          <div className="text-xs text-slate-500">No room types found for this property.</div>
        ) : (
          <div className="space-y-4">
            {roomEntries.map(([rtId, room]) => (
              <div key={rtId} className="border border-slate-200 rounded-lg p-4 space-y-3 bg-slate-50/50">
                <div className="flex items-center justify-between">
                  <div className="font-bold text-xs text-slate-900">
                    {room.room_name} <span className="text-slate-400 font-mono">({room.room_code})</span>
                  </div>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                  <div className="md:col-span-2">
                    <label className="block text-[11px] font-semibold text-slate-600 mb-1">Room Image</label>
                    <div className="flex items-center gap-2">
                      <input
                        type="text"
                        disabled={readOnly}
                        value={room.image_url || ''}
                        onChange={(e) => updateRoomField(rtId, 'image_url', e.target.value)}
                        placeholder="https://... or upload"
                        className="flex-1 px-2.5 py-1.5 rounded border border-slate-200 bg-white text-xs"
                      />
                      {!readOnly && (
                        <label className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded border border-slate-200 bg-white text-xs font-semibold cursor-pointer">
                          <ImageIcon className="w-3.5 h-3.5" /> Upload
                          <input
                            type="file"
                            accept="image/png,image/jpeg,image/webp"
                            className="hidden"
                            onChange={(e) =>
                              handleUpload(`room-${rtId}`, e.target.files?.[0], (url) =>
                                updateRoomField(rtId, 'image_url', url)
                              )
                            }
                          />
                        </label>
                      )}
                    </div>
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-600 mb-1">Room Size</label>
                    <input
                      type="text"
                      disabled={readOnly}
                      value={room.size || ''}
                      onChange={(e) => updateRoomField(rtId, 'size', e.target.value)}
                      placeholder="e.g. 340 sq.ft"
                      className="w-full px-2.5 py-1.5 rounded border border-slate-200 bg-white text-xs"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-600 mb-1">Bed Type</label>
                    <input
                      type="text"
                      disabled={readOnly}
                      value={room.bed_type || ''}
                      onChange={(e) => updateRoomField(rtId, 'bed_type', e.target.value)}
                      placeholder="e.g. 1 King Bed"
                      className="w-full px-2.5 py-1.5 rounded border border-slate-200 bg-white text-xs"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-600 mb-1">Max Adults</label>
                    <input
                      type="number"
                      min={1}
                      max={20}
                      disabled={readOnly}
                      value={room.max_adults ?? 2}
                      onChange={(e) => updateRoomField(rtId, 'max_adults', Number(e.target.value))}
                      className="w-full px-2.5 py-1.5 rounded border border-slate-200 bg-white text-xs"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-600 mb-1">Max Children</label>
                    <input
                      type="number"
                      min={0}
                      max={20}
                      disabled={readOnly}
                      value={room.max_children ?? 0}
                      onChange={(e) => updateRoomField(rtId, 'max_children', Number(e.target.value))}
                      className="w-full px-2.5 py-1.5 rounded border border-slate-200 bg-white text-xs"
                    />
                  </div>
                  <div className="md:col-span-3">
                    <label className="block text-[11px] font-semibold text-slate-600 mb-1">Room Description</label>
                    <textarea
                      rows={2}
                      disabled={readOnly}
                      value={room.description || ''}
                      onChange={(e) => updateRoomField(rtId, 'description', e.target.value)}
                      className="w-full px-2.5 py-1.5 rounded border border-slate-200 bg-white text-xs"
                    />
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* 5. Amenities & Highlights */}
      <section className="bg-white rounded-xl border border-slate-200 p-5 space-y-3">
        <h2 className="text-sm font-bold text-slate-900">5. Property Amenities &amp; Highlights</h2>
        {!readOnly && (
          <div className="flex gap-2">
            <input
              type="text"
              value={amenityInput}
              onChange={(e) => setAmenityInput(e.target.value)}
              placeholder="e.g. Free High-Speed Wi-Fi, Infinity Pool"
              className="flex-1 max-w-md px-3 py-1.5 rounded-lg border border-slate-200 text-xs"
            />
            <button
              type="button"
              onClick={() => {
                const val = amenityInput.trim();
                if (!val) return;
                if (!(cms.amenities || []).includes(val)) {
                  updateField('amenities', [...(cms.amenities || []), val]);
                }
                setAmenityInput('');
              }}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" /> Add
            </button>
          </div>
        )}
        <div className="flex flex-wrap gap-2">
          {(cms.amenities || []).map((am) => (
            <span
              key={am}
              className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-blue-50 text-[#0E63C6] text-xs font-medium"
            >
              {am}
              {!readOnly && (
                <button
                  type="button"
                  onClick={() =>
                    updateField(
                      'amenities',
                      cms.amenities.filter((x) => x !== am)
                    )
                  }
                  className="hover:text-red-600 cursor-pointer"
                >
                  ×
                </button>
              )}
            </span>
          ))}
        </div>
      </section>

      {/* 6 & 7. Contact, Location & Policies */}
      <section className="bg-white rounded-xl border border-slate-200 p-5 space-y-4">
        <h2 className="text-sm font-bold text-slate-900">6. Contact, Location &amp; Policies</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">Contact Phone</label>
            <input
              type="text"
              disabled={readOnly}
              value={cms.contact_phone || ''}
              onChange={(e) => updateField('contact_phone', e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-slate-200 text-xs"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">Contact Email</label>
            <input
              type="email"
              disabled={readOnly}
              value={cms.contact_email || ''}
              onChange={(e) => updateField('contact_email', e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-slate-200 text-xs"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">Check-in Time</label>
            <input
              type="text"
              disabled={readOnly}
              value={cms.check_in_time || ''}
              onChange={(e) => updateField('check_in_time', e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-slate-200 text-xs"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">Check-out Time</label>
            <input
              type="text"
              disabled={readOnly}
              value={cms.check_out_time || ''}
              onChange={(e) => updateField('check_out_time', e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-slate-200 text-xs"
            />
          </div>
          <div className="md:col-span-2">
            <label className="block text-xs font-semibold text-slate-600 mb-1">Address</label>
            <input
              type="text"
              disabled={readOnly}
              value={cms.address_override || ''}
              onChange={(e) => updateField('address_override', e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-slate-200 text-xs"
            />
          </div>
          <div className="md:col-span-2">
            <label className="block text-xs font-semibold text-slate-600 mb-1">Cancellation Policy</label>
            <textarea
              rows={2}
              disabled={readOnly}
              value={cms.cancellation_policy || ''}
              onChange={(e) => updateField('cancellation_policy', e.target.value)}
              className="w-full px-3 py-2 rounded-lg border border-slate-200 text-xs"
            />
          </div>
        </div>
      </section>

      {/* 8. Live Preview */}
      <section className="bg-white rounded-xl border border-slate-200 p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-bold text-slate-900">7. Public Website Preview</h2>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => setPreviewMode('desktop')}
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded text-xs font-semibold cursor-pointer ${
                previewMode === 'desktop' ? 'bg-[#0E63C6] text-white' : 'bg-slate-100 text-slate-600'
              }`}
            >
              <Monitor className="w-3.5 h-3.5" /> Desktop
            </button>
            <button
              type="button"
              onClick={() => setPreviewMode('mobile')}
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded text-xs font-semibold cursor-pointer ${
                previewMode === 'mobile' ? 'bg-[#0E63C6] text-white' : 'bg-slate-100 text-slate-600'
              }`}
            >
              <Smartphone className="w-3.5 h-3.5" /> Mobile
            </button>
          </div>
        </div>
        <div
          className={`mx-auto border border-slate-200 rounded-xl p-4 bg-[#faf9f6] space-y-3 ${
            previewMode === 'mobile' ? 'max-w-sm' : 'w-full'
          }`}
        >
          <div className="flex items-center justify-between border-b border-slate-200 pb-2">
            <div>
              <div className="font-bold text-sm text-slate-900">{cms.hotel_name_override || cms.property_name}</div>
              <div className="text-[11px] text-slate-500">{cms.tagline || 'Official Direct Booking'}</div>
            </div>
            <span
              className="px-2.5 py-1 rounded text-white text-[11px] font-semibold"
              style={{ background: cms.theme_color || '#b4882b' }}
            >
              {cms.banner_cta_text || 'Book Now'}
            </span>
          </div>
          <p className="text-xs text-slate-600">{cms.description || 'Property description preview...'}</p>
          <div className="text-[11px] text-slate-500">
            Check-in: <strong>{cms.check_in_time}</strong> · Check-out: <strong>{cms.check_out_time}</strong>
          </div>
        </div>
      </section>
    </form>
  );
}
