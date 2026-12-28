import { Suspense, useCallback, useMemo, useState } from 'react';
import { Outlet } from 'react-router-dom';
import Sidebar from './Sidebar';
import Header from './Header';
import Modal from '../common/Modal';
import { PageContentSkeleton } from '../common/Skeleton';

export default function AdminLayout() {
  const [sidebarOpen, setSidebarOpen] = useState(() =>
    typeof window !== 'undefined' ? window.innerWidth >= 1024 : true
  );
  const [searchQuery, setSearchQuery] = useState('');
  const [billingModalOpen, setBillingModalOpen] = useState(false);

  const handleCloseSidebar = useCallback(() => setSidebarOpen(false), []);
  const handleToggleSidebar = useCallback(() => setSidebarOpen((prev) => !prev), []);
  const handleOpenBilling = useCallback(() => setBillingModalOpen(true), []);
  const outletContext = useMemo(() => ({ searchQuery }), [searchQuery]);

  return (
    <div className="h-screen overflow-hidden flex bg-[#F7F9FC] text-slate-900">
      <Sidebar
        isOpen={sidebarOpen}
        onClose={handleCloseSidebar}
        onPayNowClick={handleOpenBilling}
      />

      <div className="flex-1 flex flex-col min-w-0">
        <Header
          onToggleSidebar={handleToggleSidebar}
          searchQuery={searchQuery}
          onSearchChange={setSearchQuery}
        />

        <main className="flex-1 min-h-0 p-4 sm:p-6 overflow-y-auto overflow-x-hidden sidebar-scroll">
          <Suspense fallback={<PageContentSkeleton />}>
            <Outlet context={outletContext} />
          </Suspense>
        </main>
      </div>

      <Modal
        isOpen={billingModalOpen}
        onClose={() => setBillingModalOpen(false)}
        title="AIHMS Subscription & Support"
        subtitle="Manage your PMS & Channel Manager billing plan"
      >
        <div className="space-y-4 text-sm text-slate-600">
          <div className="rounded-lg bg-[#F8FAFC] border border-slate-200 p-4">
            <div className="flex items-center justify-between">
              <span className="font-semibold text-slate-900">Enterprise Multi-Property Plan</span>
              <span className="px-2 py-0.5 rounded bg-emerald-100 text-emerald-700 text-xs font-semibold">
                Active
              </span>
            </div>
            <p className="text-xs text-slate-500 mt-1">
              Next billing cycle: 01 Jan 2027 · Includes Unlimited OTA Sync
            </p>
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setBillingModalOpen(false)}
              className="px-4 py-2 rounded-lg border border-slate-200 text-xs font-semibold text-slate-700 hover:bg-slate-50 cursor-pointer"
            >
              Close
            </button>
            <button
              type="button"
              onClick={() => setBillingModalOpen(false)}
              className="px-4 py-2 rounded-lg bg-[#0E63C6] text-white text-xs font-semibold hover:bg-[#0B53A8] cursor-pointer"
            >
              Proceed to Payment
            </button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
