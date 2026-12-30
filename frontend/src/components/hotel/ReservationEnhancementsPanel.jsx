import { useCallback, useEffect, useRef, useState } from 'react';
import { Camera, FileText, MessageSquarePlus, Trash2, Upload, UserPlus, Users, X } from 'lucide-react';
import { hotelOwnerApi } from '../../services/api';

const BOOKING_THROUGH_OPTIONS = [
  { value: 'walk_in', label: 'Walk-in' },
  { value: 'whatsapp', label: 'WhatsApp' },
  { value: 'phone', label: 'Phone' },
  { value: 'booking_engine', label: 'Online / Booking Engine' },
  { value: 'ota', label: 'OTA' },
  { value: 'travel_agent', label: 'Travel Agent' },
  { value: 'corporate', label: 'Corporate' },
  { value: 'other', label: 'Other' },
];

const DOC_TYPE_OPTIONS = [
  { value: 'aadhaar_masked', label: 'Masked Aadhaar' },
  { value: 'passport', label: 'Passport' },
  { value: 'driving_licence', label: 'Driving Licence' },
  { value: 'voter_id', label: 'Voter ID' },
  { value: 'other', label: 'Other Valid ID' },
];

export default function ReservationEnhancementsPanel({ booking, onUpdated }) {
  const bookingId = booking?.id;
  const [bookingThrough, setBookingThrough] = useState(booking?.booking_through || '');
  const [remarks, setRemarks] = useState([]);
  const [remarkInput, setRemarkInput] = useState('');
  const [savingRemark, setSavingRemark] = useState(false);
  const [addingGuest, setAddingGuest] = useState(false);
  const [uploadingPhotoGuestId, setUploadingPhotoGuestId] = useState(null);
  const [uploadingDocGuestId, setUploadingDocGuestId] = useState(null);
  const [deletingKey, setDeletingKey] = useState('');
  const [updatingBookingThrough, setUpdatingBookingThrough] = useState(false);
  const [cameraStatus, setCameraStatus] = useState('');
  const [editingGuestId, setEditingGuestId] = useState(null);
  const [editGuestForm, setEditGuestForm] = useState({ full_name: '', guest_type: 'adult', phone_number: '' });
  const [savingGuestEdit, setSavingGuestEdit] = useState(false);
  const [guests, setGuests] = useState([]);
  const [guestForm, setGuestForm] = useState({
    full_name: '',
    guest_type: 'adult',
    is_primary: false,
    age: '',
    phone_number: '',
    address: '',
  });
  const [photoConsent, setPhotoConsent] = useState(false);
  const [docConsent, setDocConsent] = useState(false);
  const [docType, setDocType] = useState('passport');
  const [docMasked, setDocMasked] = useState('');
  const [cameraGuestId, setCameraGuestId] = useState(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const mutationVersionRef = useRef(0);

  const loadAll = useCallback(async () => {
    if (!bookingId) return;
    try {
      const [remRes, guestRes] = await Promise.all([
        hotelOwnerApi.getBookingRemarks(bookingId),
        hotelOwnerApi.getBookingGuests(bookingId),
      ]);
      const rawRemarks = Array.isArray(remRes?.remarks) ? remRes.remarks : [];
      const seen = new Set();
      const uniqueRemarks = [];
      for (const r of rawRemarks) {
        const key = (r?.remark_text || '').trim().toLowerCase();
        if (!key || seen.has(key)) continue;
        seen.add(key);
        uniqueRemarks.push(r);
      }
      setRemarks(uniqueRemarks);
      if (remRes?.booking_through !== undefined) {
        setBookingThrough(remRes.booking_through || '');
      }
      setGuests(guestRes?.guests || []);
    } catch (err) {
      setError(err?.message || 'Failed to load reservation details.');
    }
  }, [bookingId]);

  useEffect(() => {
    setNotice('');
    setError('');
    setBookingThrough(booking?.booking_through || '');
    loadAll();
    return () => {
      setNotice('');
      setError('');
    };
  }, [booking?.booking_through, loadAll]);

  useEffect(() => {
    return () => {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop());
      }
    };
  }, []);

  const handleSaveBookingThrough = async (val) => {
    setBookingThrough(val);
    if (!val) return;
    try {
      await hotelOwnerApi.updateBookingThrough(bookingId, val);
      setNotice('Booking source updated.');
      onUpdated?.();
    } catch (err) {
      setError(err?.message || 'Failed to update booking source.');
    }
  };

  const handleAddRemark = async (e) => {
    e.preventDefault();
    const cleaned = remarkInput.trim();
    if (!cleaned || savingRemark) return;
    if (remarks.some((r) => (r.remark_text || '').trim().toLowerCase() === cleaned.toLowerCase())) {
      setError('This remark already exists. Please enter a different remark.');
      return;
    }
    setSavingRemark(true);
    setError('');
    try {
      const created = await hotelOwnerApi.addBookingRemark(bookingId, { remark_text: cleaned });
      mutationVersionRef.current += 1;
      setRemarkInput('');
      setRemarks((prev) => [
        ...prev,
        created?.id ? created : { id: Date.now(), remark_text: cleaned },
      ]);
      setNotice('Remark added.');
    } catch (err) {
      setError(err?.message || 'Failed to add remark.');
    } finally {
      setSavingRemark(false);
    }
  };

  const handleAddGuest = async (e) => {
    e.preventDefault();
    if (!guestForm.full_name.trim() || addingGuest) return;
    setAddingGuest(true);
    setError('');
    try {
      await hotelOwnerApi.addBookingGuest(bookingId, {
        ...guestForm,
        age: guestForm.age ? Number(guestForm.age) : null,
      });
      setGuestForm({ full_name: '', guest_type: 'adult', is_primary: false, age: '', phone_number: '', address: '' });
      setNotice('Guest added.');
      await loadAll();
    } catch (err) {
      setError(err?.message || 'Failed to add guest.');
    } finally {
      setAddingGuest(false);
    }
  };

  const startCamera = async (guestId) => {
    setError('');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: true });
      streamRef.current = stream;
      setCameraGuestId(guestId);
      setTimeout(() => {
        if (videoRef.current) videoRef.current.srcObject = stream;
      }, 50);
    } catch {
      setError('Camera permission denied or unavailable. Please upload a photo file instead.');
    }
  };

  const captureAndUploadPhoto = async (guestId) => {
    if (!photoConsent) {
      setError('Please confirm guest photo consent before capturing.');
      return;
    }
    const video = videoRef.current;
    if (!video) return;
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth || 640;
    canvas.height = video.videoHeight || 480;
    canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(async (blob) => {
      if (!blob) return;
      try {
        await hotelOwnerApi.uploadGuestPhoto(bookingId, guestId, new File([blob], 'guest.jpg', { type: 'image/jpeg' }), true);
        if (streamRef.current) streamRef.current.getTracks().forEach((t) => t.stop());
        setCameraGuestId(null);
        setNotice('Guest photo captured and saved.');
        await loadAll();
      } catch (err) {
        setError(err?.message || 'Failed to save captured photo.');
      }
    }, 'image/jpeg', 0.9);
  };

  const handlePhotoUpload = async (guestId, file) => {
    if (!file) return;
    if (!photoConsent) {
      setError('Please confirm guest photo consent before uploading.');
      return;
    }
    try {
      await hotelOwnerApi.uploadGuestPhoto(bookingId, guestId, file, true);
      setNotice('Guest photo uploaded.');
      await loadAll();
    } catch (err) {
      setError(err?.message || 'Photo upload failed.');
    }
  };

  const handleDocUpload = async (guestId, file) => {
    if (!file) return;
    if (!docConsent) {
      setError('Please confirm guest ID document consent before uploading.');
      return;
    }
    try {
      await hotelOwnerApi.uploadGuestDocument(bookingId, guestId, file, docType, true, docMasked);
      setDocMasked('');
      setNotice('Identity document uploaded.');
      await loadAll();
    } catch (err) {
      setError(err?.message || 'Document upload failed.');
    }
  };

  return (
    <div className="space-y-4 border-t border-slate-200 pt-4 mt-4">
      {error && <div className="text-xs text-red-700 bg-red-50 border border-red-200 rounded px-3 py-2">{error}</div>}
      {notice && <div className="text-xs text-emerald-700 bg-emerald-50 border border-emerald-200 rounded px-3 py-2">{notice}</div>}

      {/* Booking Through */}
      <div className="flex flex-wrap items-center gap-3">
        <label className="text-xs font-semibold text-slate-700">Booking Through:</label>
        <select
          value={bookingThrough}
          onChange={(e) => handleSaveBookingThrough(e.target.value)}
          className="text-xs border border-slate-200 rounded px-2.5 py-1.5 bg-white"
        >
          <option value="">Select source...</option>
          {BOOKING_THROUGH_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>{o.label}</option>
          ))}
        </select>
      </div>

      {/* Reservation Remarks */}
      <div className="space-y-2">
        <h4 className="text-xs font-bold text-slate-800 flex items-center gap-1.5">
          <MessageSquarePlus className="w-3.5 h-3.5 text-[#0E63C6]" /> Reservation Remarks
        </h4>
        <form onSubmit={handleAddRemark} className="flex gap-2">
          <input
            type="text"
            value={remarkInput}
            onChange={(e) => {
              setRemarkInput(e.target.value);
              if (error) setError('');
            }}
            placeholder="Type your remark..."
            className="flex-1 text-xs border border-slate-200 rounded px-2.5 py-1.5"
          />
          <button
            type="submit"
            disabled={!remarkInput.trim() || savingRemark}
            className="text-xs font-semibold bg-[#0E63C6] text-white px-3 py-1.5 rounded disabled:opacity-50"
          >
            {savingRemark ? 'Saving...' : 'Add'}
          </button>
        </form>
        {remarks.length > 0 && (
          <div className="flex flex-wrap gap-1.5 pt-1">
            {remarks.map((r) => (
              <span
                key={r.id}
                className="inline-flex items-center gap-1 rounded-full bg-blue-50 border border-blue-200 px-2.5 py-0.5 text-[11px] font-medium text-[#0E63C6]"
                title={r.created_by_name ? `Added by ${r.created_by_name}` : undefined}
              >
                <span>{r.remark_text}</span>
                <button
                  type="button"
                  disabled={deletingKey === `remark-${r.id}`}
                  onClick={async () => {
                    if (!window.confirm(`Delete remark "${r.remark_text}"?`)) return;
                    setDeletingKey(`remark-${r.id}`);
                    setError('');
                    try {
                      await hotelOwnerApi.deleteBookingRemark(bookingId, r.id);
                      mutationVersionRef.current += 1;
                      setRemarks((prev) => prev.filter((item) => item.id !== r.id));
                      setNotice('Remark deleted.');
                    } catch (err) {
                      setError(err?.message || 'Failed to delete remark.');
                    } finally {
                      setDeletingKey('');
                    }
                  }}
                  className="hover:text-red-600 disabled:opacity-50"
                  aria-label={`Remove ${r.remark_text}`}
                >
                  {deletingKey === `remark-${r.id}` ? '...' : <X className="w-3 h-3" />}
                </button>
              </span>
            ))}
          </div>
        )}
      </div>

      {/* Occupied Guests, Photo Capture & ID Proofs */}
      <div className="space-y-2">
        <h4 className="text-xs font-bold text-slate-800 flex items-center gap-1.5">
          <Users className="w-3.5 h-3.5 text-[#0E63C6]" /> Occupied Guests & ID Proofs ({guests.length})
        </h4>
        <form onSubmit={handleAddGuest} className="grid grid-cols-2 sm:grid-cols-4 gap-2">
          <input
            type="text"
            value={guestForm.full_name}
            onChange={(e) => setGuestForm({ ...guestForm, full_name: e.target.value })}
            placeholder="Guest full name"
            className="text-xs border border-slate-200 rounded px-2 py-1.5"
            required
          />
          <select
            value={guestForm.guest_type}
            onChange={(e) => setGuestForm({ ...guestForm, guest_type: e.target.value })}
            className="text-xs border border-slate-200 rounded px-2 py-1.5 bg-white"
          >
            <option value="adult">Adult</option>
            <option value="child">Child</option>
          </select>
          <input
            type="text"
            value={guestForm.phone_number}
            onChange={(e) => setGuestForm({ ...guestForm, phone_number: e.target.value })}
            placeholder="Mobile number"
            className="text-xs border border-slate-200 rounded px-2 py-1.5"
          />
          <button type="submit" className="text-xs font-semibold bg-slate-800 text-white px-3 py-1.5 rounded flex items-center justify-center gap-1">
            <UserPlus className="w-3.5 h-3.5" /> Add Guest
          </button>
        </form>

        <div className="flex flex-wrap gap-4 text-[11px] text-slate-600 pt-1">
          <label className="flex items-center gap-1.5">
            <input type="checkbox" checked={photoConsent} onChange={(e) => setPhotoConsent(e.target.checked)} />
            Guest photo consent obtained
          </label>
          <label className="flex items-center gap-1.5">
            <input type="checkbox" checked={docConsent} onChange={(e) => setDocConsent(e.target.checked)} />
            ID proof consent obtained
          </label>
          <select value={docType} onChange={(e) => setDocType(e.target.value)} className="border border-slate-200 rounded px-2 py-0.5 bg-white">
            {DOC_TYPE_OPTIONS.map((d) => <option key={d.value} value={d.value}>{d.label}</option>)}
          </select>
          <input
            type="text"
            value={docMasked}
            onChange={(e) => setDocMasked(e.target.value)}
            placeholder="Last 4 / Masked ID"
            className="border border-slate-200 rounded px-2 py-0.5 w-32"
          />
        </div>

        {cameraGuestId && (
          <div className="p-2 border border-slate-200 rounded bg-slate-50 space-y-2">
            <video ref={videoRef} autoPlay playsInline className="w-48 h-36 rounded bg-black object-cover" />
            <button type="button" onClick={() => captureAndUploadPhoto(cameraGuestId)} className="text-xs bg-[#0E63C6] text-white px-3 py-1 rounded">
              Capture & Save
            </button>
          </div>
        )}

        <div className="space-y-1.5">
          {guests.map((g) => (
            <div key={g.id} className="text-xs border border-slate-200 rounded p-2.5 flex flex-wrap items-center justify-between gap-2 bg-white">
              <div>
                <span className="font-semibold text-slate-900">{g.full_name}</span>{' '}
                <span className="text-[11px] text-slate-500">({g.guest_type}{g.is_primary ? ', Primary' : ''})</span>
                {g.has_photo && <span className="ml-2 text-[11px] text-emerald-700 font-medium">Photo saved</span>}
                {(g.documents || []).map((d) => (
                  <a
                    key={d.id}
                    href={hotelOwnerApi.guestDocumentUrl(bookingId, g.id, d.id)}
                    target="_blank"
                    rel="noreferrer"
                    className="ml-2 inline-flex items-center gap-0.5 text-[11px] text-[#0E63C6] underline"
                  >
                    <FileText className="w-3 h-3" /> {d.doc_type}
                  </a>
                ))}
              </div>
              <div className="flex items-center gap-2">
                <button type="button" onClick={() => startCamera(g.id)} className="text-[11px] px-2 py-1 border border-slate-200 rounded inline-flex items-center gap-1">
                  <Camera className="w-3 h-3" /> Camera
                </button>
                <label className="text-[11px] px-2 py-1 border border-slate-200 rounded inline-flex items-center gap-1 cursor-pointer">
                  <Upload className="w-3 h-3" /> Photo
                  <input type="file" accept="image/*" className="hidden" onChange={(e) => handlePhotoUpload(g.id, e.target.files?.[0])} />
                </label>
                <label className="text-[11px] px-2 py-1 border border-slate-200 rounded inline-flex items-center gap-1 cursor-pointer">
                  <FileText className="w-3 h-3" /> ID Proof
                  <input type="file" accept="image/*,.pdf" className="hidden" onChange={(e) => handleDocUpload(g.id, e.target.files?.[0])} />
                </label>
                <button
                  type="button"
                  onClick={() => {
                    setEditingGuestId(g.id);
                    setEditGuestForm({
                      full_name: g.full_name || '',
                      guest_type: g.guest_type || 'adult',
                      phone_number: g.phone_number || '',
                    });
                  }}
                  className="text-[11px] px-2 py-1 border border-slate-200 rounded text-slate-700 hover:bg-slate-50"
                >
                  Edit
                </button>
                <button
                  type="button"
                  disabled={deletingKey === `guest-${g.id}`}
                  onClick={async () => {
                    if (!window.confirm(`Delete guest "${g.full_name}"?`)) return;
                    setDeletingKey(`guest-${g.id}`);
                    setError('');
                    try {
                      await hotelOwnerApi.deleteBookingGuest(bookingId, g.id);
                      setNotice('Guest deleted.');
                      await loadAll();
                    } catch (err) {
                      setError(err?.message || 'Failed to delete guest.');
                    } finally {
                      setDeletingKey('');
                    }
                  }}
                  className="text-red-600 p-1 disabled:opacity-50 text-[11px] font-semibold inline-flex items-center gap-1"
                  title="Delete guest"
                >
                  {deletingKey === `guest-${g.id}` ? 'Deleting...' : <Trash2 className="w-3.5 h-3.5" />}
                </button>
              </div>
              {editingGuestId === g.id && (
                <div className="mt-2 pt-2 border-t border-slate-100 grid grid-cols-1 sm:grid-cols-4 gap-2 items-center">
                  <input
                    type="text"
                    value={editGuestForm.full_name}
                    onChange={(e) => setEditGuestForm((f) => ({ ...f, full_name: e.target.value }))}
                    placeholder="Full name"
                    className="text-xs border border-slate-200 rounded px-2 py-1"
                  />
                  <select
                    value={editGuestForm.guest_type}
                    onChange={(e) => setEditGuestForm((f) => ({ ...f, guest_type: e.target.value }))}
                    className="text-xs border border-slate-200 rounded px-2 py-1"
                  >
                    <option value="adult">Adult</option>
                    <option value="child">Child</option>
                  </select>
                  <input
                    type="text"
                    value={editGuestForm.phone_number}
                    onChange={(e) => setEditGuestForm((f) => ({ ...f, phone_number: e.target.value }))}
                    placeholder="Mobile number"
                    className="text-xs border border-slate-200 rounded px-2 py-1"
                  />
                  <div className="flex gap-1.5">
                    <button
                      type="button"
                      disabled={savingGuestEdit || !editGuestForm.full_name.trim()}
                      onClick={async () => {
                        setSavingGuestEdit(true);
                        setError('');
                        try {
                          const updated = await hotelOwnerApi.updateBookingGuest(bookingId, g.id, editGuestForm);
                          setGuests((prev) =>
                            prev.map((item) => (item.id === g.id ? { ...item, ...editGuestForm, ...(updated || {}) } : item))
                          );
                          setEditingGuestId(null);
                          setNotice('Guest updated.');
                          await loadAll();
                        } catch (err) {
                          setError(err?.message || 'Failed to update guest.');
                        } finally {
                          setSavingGuestEdit(false);
                        }
                      }}
                      className="text-[11px] font-semibold bg-[#0E63C6] text-white px-2.5 py-1 rounded disabled:opacity-50"
                    >
                      {savingGuestEdit ? 'Saving...' : 'Save'}
                    </button>
                    <button
                      type="button"
                      onClick={() => setEditingGuestId(null)}
                      className="text-[11px] px-2 py-1 border border-slate-200 rounded text-slate-600"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
