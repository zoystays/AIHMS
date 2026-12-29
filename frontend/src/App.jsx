import { lazy, Suspense } from 'react';
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import { PlatformAuthProvider } from './context/PlatformAuthContext';
import { HotelStaffAuthProvider } from './context/HotelStaffAuthContext';
import ProtectedRoute from './components/common/ProtectedRoute';
import HotelProtectedRoute from './components/common/HotelProtectedRoute';
import SubscriptionNoticePage from './pages/hotel/SubscriptionNoticePage';
import PlatformProtectedRoute from './components/platform/PlatformProtectedRoute';
import HotelStaffProtectedRoute from './components/hotel/HotelStaffProtectedRoute';
import { PageContentSkeleton } from './components/common/Skeleton';

const AdminLayout = lazy(() => import('./components/layout/AdminLayout'));
const HotelLayout = lazy(() => import('./components/hotel/HotelLayout'));
const LoginPage = lazy(() => import('./pages/LoginPage'));
const HotelLoginPage = lazy(() => import('./pages/hotel/HotelLoginPage'));
const HotelChangePasswordPage = lazy(() => import('./pages/hotel/HotelChangePasswordPage'));

const PublicHotelPage = lazy(() => import('./pages/PublicHotelPage'));

const DashboardPage = lazy(() => import('./pages/DashboardPage'));
const HotelsPage = lazy(() => import('./pages/HotelsPage'));
const HotelDetailsPage = lazy(() => import('./pages/HotelDetailsPage'));
const OnboardPropertyPage = lazy(() => import('./pages/OnboardPropertyPage'));
const RoomsPage = lazy(() => import('./pages/RoomsPage'));
const UpdateRatesPage = lazy(() => import('./pages/UpdateRatesPage'));
const UpdateRoomsPage = lazy(() => import('./pages/UpdateRoomsPage'));
const BookingEngineCmsSectionPage = lazy(() => import('./pages/hotel/BookingEngineCmsSectionPage'));
const HotelSectionPlaceholderPage = lazy(() => import('./pages/hotel/HotelSectionPlaceholderPage'));
const MakeReservationPage = lazy(() => import('./pages/hotel/MakeReservationPage'));
const RoomChartPage = lazy(() => import('./pages/hotel/RoomChartPage'));
const HotelOtaPage = lazy(() => import('./pages/hotel/HotelOtaPage'));
const HotelRoomsRatesPage = lazy(() => import('./pages/hotel/HotelRoomsRatesPage'));
const BookingsPage = lazy(() => import('./pages/BookingsPage'));
const UsersPage = lazy(() => import('./pages/UsersPage'));
const PlatformSubUsersPage = lazy(() => import('./pages/PlatformSubUsersPage'));
const MasterRatePlansPage = lazy(() => import('./pages/MasterRatePlansPage'));
const LogsPage = lazy(() => import('./pages/LogsPage'));
const SettingsPage = lazy(() => import('./pages/SettingsPage'));

const PlatformLayout = lazy(() => import('./components/platform/PlatformLayout'));
const PlatformDashboardPage = lazy(() =>
  import('./pages/platform/PlatformDashboardPage').then((m) => ({ default: m.PlatformDashboardPage }))
);
const PlatformHotelsPage = lazy(() =>
  import('./pages/platform/PlatformDashboardPage').then((m) => ({ default: m.PlatformHotelsPage }))
);
const PlatformBookingsPage = lazy(() =>
  import('./pages/platform/PlatformDashboardPage').then((m) => ({ default: m.PlatformBookingsPage }))
);
const PlatformRoomsPage = lazy(() =>
  import('./pages/platform/PlatformDashboardPage').then((m) => ({ default: m.PlatformRoomsPage }))
);
const PlatformLogsPage = lazy(() =>
  import('./pages/platform/PlatformDashboardPage').then((m) => ({ default: m.PlatformLogsPage }))
);

const HotelStaffManagementPage = lazy(() => import('./pages/hotel/HotelStaffManagementPage'));
const HotelOwnerHotelsPage = lazy(() => import('./pages/hotel/HotelOwnerHotelsPage'));
const HotelBookingEnginePage = lazy(() => import('./pages/hotel/HotelBookingEnginePage'));
const ManageRatesInventoryPage = lazy(() => import('./pages/hotel/ManageRatesInventoryPage'));
const HotelStaffLayout = lazy(() => import('./components/hotel/HotelStaffLayout'));
const HotelStaffDashboardPage = lazy(() =>
  import('./pages/hotel/HotelStaffPortalPages').then((m) => ({ default: m.HotelStaffDashboardPage }))
);
const HotelStaffUpdateRoomsPage = lazy(() =>
  import('./pages/hotel/HotelStaffPortalPages').then((m) => ({ default: m.HotelStaffUpdateRoomsPage }))
);
const HotelStaffUpdateRatesPage = lazy(() =>
  import('./pages/hotel/HotelStaffPortalPages').then((m) => ({ default: m.HotelStaffUpdateRatesPage }))
);
const HotelStaffReservationsPage = lazy(() =>
  import('./pages/hotel/HotelStaffPortalPages').then((m) => ({ default: m.HotelStaffReservationsPage }))
);
const HotelStaffGuestsPage = lazy(() =>
  import('./pages/hotel/HotelStaffPortalPages').then((m) => ({ default: m.HotelStaffGuestsPage }))
);
const HotelStaffReportsPage = lazy(() =>
  import('./pages/hotel/HotelStaffPortalPages').then((m) => ({ default: m.HotelStaffReportsPage }))
);

const HotelDashboardOverview = lazy(() =>
  import('./pages/hotel/HotelPortalPages').then((m) => ({ default: m.HotelDashboardOverview }))
);
const HotelMyPropertyPage = lazy(() =>
  import('./pages/hotel/HotelPortalPages').then((m) => ({ default: m.HotelMyPropertyPage }))
);
const HotelRoomsPage = lazy(() =>
  import('./pages/hotel/HotelPortalPages').then((m) => ({ default: m.HotelRoomsPage }))
);
const HotelRatesPage = lazy(() =>
  import('./pages/hotel/HotelPortalPages').then((m) => ({ default: m.HotelRatesPage }))
);
const HotelReservationsPage = lazy(() =>
  import('./pages/hotel/HotelPortalPages').then((m) => ({ default: m.HotelReservationsPage }))
);
const HotelGuestsPage = lazy(() =>
  import('./pages/hotel/HotelPortalPages').then((m) => ({ default: m.HotelGuestsPage }))
);
const HotelReportsPage = lazy(() =>
  import('./pages/hotel/HotelPortalPages').then((m) => ({ default: m.HotelReportsPage }))
);
const HotelProfilePage = lazy(() =>
  import('./pages/hotel/HotelPortalPages').then((m) => ({ default: m.HotelProfilePage }))
);

function RouteLoader() {
  return (
    <div className="p-6 max-w-6xl mx-auto">
      <PageContentSkeleton />
    </div>
  );
}

function HotelToPropertyRedirect() {
  const location = useLocation();
  const nextPath = location.pathname.replace(/^\/hotel(?=\/|$)/, '/property');
  return <Navigate to={`${nextPath}${location.search}${location.hash}`} replace state={location.state} />;
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Suspense fallback={<RouteLoader />}>
          <Routes>
            {/* Super Admin Routes */}
            <Route path="/login" element={<LoginPage />} />
            <Route path="/" element={<Navigate to="/login" replace />} />

            <Route element={<ProtectedRoute />}>
              <Route path="/admin" element={<AdminLayout />}>
                <Route index element={<Navigate to="/admin/dashboard" replace />} />
                <Route path="dashboard" element={<DashboardPage />} />
                <Route path="hotels" element={<HotelsPage />} />
                <Route path="hotels/:hotelId" element={<HotelDetailsPage />} />
                <Route path="rooms" element={<RoomsPage />} />
                <Route path="bookings" element={<BookingsPage />} />
                <Route path="users" element={<UsersPage />} />
                <Route path="sub-users" element={<PlatformSubUsersPage />} />
                <Route path="master/rate-plans" element={<MasterRatePlansPage />} />
                <Route path="logs" element={<LogsPage />} />
                <Route path="settings" element={<SettingsPage />} />
              </Route>
            </Route>

            {/* Legacy /hotel/* -> /property/* redirects (preserving path, query, hash, and state) */}
            <Route path="/hotel" element={<HotelToPropertyRedirect />} />
            <Route path="/hotel/*" element={<HotelToPropertyRedirect />} />

            {/* Separate Property Admin / Property Owner Routes */}
            <Route path="/property/login" element={<Navigate to="/login" replace />} />
            <Route path="/property/onboard" element={<OnboardPropertyPage />} />
            <Route
              path="/property/staff/login"
              element={<Navigate to="/login" replace />}
            />
            <Route
              element={
                <HotelStaffAuthProvider>
                  <HotelStaffProtectedRoute />
                </HotelStaffAuthProvider>
              }
            >
              <Route path="/property/staff" element={<HotelStaffLayout />}>
                <Route index element={<Navigate to="/property/staff/dashboard" replace />} />
                <Route path="dashboard" element={<HotelStaffDashboardPage />} />
                <Route path="update-rooms" element={<HotelStaffUpdateRoomsPage />} />
                <Route path="update-rates" element={<HotelStaffUpdateRatesPage />} />
                <Route path="reservations" element={<HotelStaffReservationsPage />} />
                <Route path="guests" element={<HotelStaffGuestsPage />} />
                <Route path="reports" element={<HotelStaffReportsPage />} />
              </Route>
            </Route>
            <Route path="/property/:slug" element={<PublicHotelPage />} />
            <Route path="/property/subscription-notice" element={<SubscriptionNoticePage />} />
            <Route element={<HotelProtectedRoute />}>
              <Route path="/property/change-password" element={<HotelChangePasswordPage />} />
              <Route path="/property" element={<HotelLayout />}>
                <Route index element={<Navigate to="/property/dashboard" replace />} />
                <Route path="dashboard" element={<HotelDashboardOverview />} />
                <Route path="hotels" element={<HotelOwnerHotelsPage />} />
                <Route path="update-rooms" element={<ManageRatesInventoryPage />} />
                <Route path="update-rates" element={<UpdateRatesPage />} />
                <Route path="property" element={<HotelMyPropertyPage />} />
                <Route path="rooms" element={<HotelRoomsPage />} />
                <Route path="rates" element={<HotelRatesPage />} />
                <Route path="rooms-rates" element={<HotelRoomsRatesPage />} />
                <Route path="reservations" element={<HotelReservationsPage />} />
                <Route path="booking-engine" element={<HotelBookingEnginePage />} />
                <Route path="booking-engine/profile" element={<BookingEngineCmsSectionPage section="profile" />} />
                <Route path="booking-engine/banner" element={<BookingEngineCmsSectionPage section="banner" />} />
                <Route path="booking-engine/gallery" element={<BookingEngineCmsSectionPage section="gallery" />} />
                <Route path="booking-engine/rooms" element={<BookingEngineCmsSectionPage section="rooms" />} />
                <Route path="booking-engine/amenities" element={<BookingEngineCmsSectionPage section="amenities" />} />
                <Route path="booking-engine/policies" element={<BookingEngineCmsSectionPage section="policies" />} />
                <Route path="booking-engine/contact" element={<BookingEngineCmsSectionPage section="contact" />} />
                <Route path="booking-engine/preview" element={<BookingEngineCmsSectionPage section="preview" />} />
                <Route path="manage-rates-inventory" element={<UpdateRoomsPage />} />
                <Route path="guests" element={<HotelGuestsPage />} />
                <Route path="reports" element={<HotelReportsPage />} />
                <Route path="pms/make-reservation" element={<MakeReservationPage />} />
                <Route path="room-chart" element={<RoomChartPage />} />
                <Route path="pms/hold-booking" element={<HotelSectionPlaceholderPage title="Hold Booking" />} />
                <Route path="pms/booking-report" element={<HotelSectionPlaceholderPage title="Booking Report" />} />
                <Route path="pms/today-checkin" element={<HotelSectionPlaceholderPage title="Today Check-in (In-Out)" />} />
                <Route path="pms/credit-report" element={<HotelSectionPlaceholderPage title="Credit Report" />} />
                <Route path="reports/revenue" element={<HotelSectionPlaceholderPage title="Revenue Report" />} />
                <Route path="reports/occupancy" element={<HotelSectionPlaceholderPage title="Occupancy Report" />} />
                <Route path="reports/inventory-logs" element={<HotelSectionPlaceholderPage title="Inventory Logs" />} />
                <Route path="reports/rate-logs" element={<HotelSectionPlaceholderPage title="Rate Logs" />} />
                <Route path="reports/booking-analytics" element={<HotelSectionPlaceholderPage title="Booking Analytics" />} />
                <Route path="reports/administration" element={<HotelSectionPlaceholderPage title="Administration Report" />} />
                <Route path="reports/payment" element={<HotelSectionPlaceholderPage title="Payment Report" />} />
                <Route path="ota" element={<HotelOtaPage />} />
                <Route path="payment-request" element={<HotelSectionPlaceholderPage title="Payment Request" description="Payment Request management is not yet implemented." />} />
                <Route path="profile" element={<HotelProfilePage />} />
                <Route path="staff-management" element={<HotelStaffManagementPage />} />
              </Route>
            </Route>

            {/* Separate Platform Sub-User Routes */}
            <Route
              path="/platform/login"
              element={<Navigate to="/login" replace />}
            />
            <Route
              element={
                <PlatformAuthProvider>
                  <PlatformProtectedRoute />
                </PlatformAuthProvider>
              }
            >
              <Route path="/platform" element={<PlatformLayout />}>
                <Route index element={<Navigate to="/platform/dashboard" replace />} />
                <Route path="dashboard" element={<PlatformDashboardPage />} />
                <Route path="hotels" element={<PlatformHotelsPage />} />
                <Route path="bookings" element={<PlatformBookingsPage />} />
                <Route path="rooms" element={<PlatformRoomsPage />} />
                <Route path="logs" element={<PlatformLogsPage />} />
              </Route>
            </Route>

            <Route path="*" element={<Navigate to="/login" replace />} />
          </Routes>
        </Suspense>
      </BrowserRouter>
    </AuthProvider>
  );
}
