import { lazy, Suspense } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import ProtectedRoute from './components/common/ProtectedRoute';
import HotelProtectedRoute from './components/common/HotelProtectedRoute';
import { PageContentSkeleton } from './components/common/Skeleton';

const AdminLayout = lazy(() => import('./components/layout/AdminLayout'));
const HotelLayout = lazy(() => import('./components/hotel/HotelLayout'));
const LoginPage = lazy(() => import('./pages/LoginPage'));
const HotelLoginPage = lazy(() => import('./pages/hotel/HotelLoginPage'));

const PublicHotelPage = lazy(() => import('./pages/PublicHotelPage'));

const DashboardPage = lazy(() => import('./pages/DashboardPage'));
const HotelsPage = lazy(() => import('./pages/HotelsPage'));
const HotelDetailsPage = lazy(() => import('./pages/HotelDetailsPage'));
const OnboardPropertyPage = lazy(() => import('./pages/OnboardPropertyPage'));
const RoomsPage = lazy(() => import('./pages/RoomsPage'));
const UpdateRatesPage = lazy(() => import('./pages/UpdateRatesPage'));
const UpdateRoomsPage = lazy(() => import('./pages/UpdateRoomsPage'));
const BookingsPage = lazy(() => import('./pages/BookingsPage'));
const UsersPage = lazy(() => import('./pages/UsersPage'));
const LogsPage = lazy(() => import('./pages/LogsPage'));
const SettingsPage = lazy(() => import('./pages/SettingsPage'));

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
                <Route path="logs" element={<LogsPage />} />
                <Route path="settings" element={<SettingsPage />} />
              </Route>
            </Route>

            {/* Separate Hotel Admin / Hotel Owner Routes */}
            <Route path="/hotel/login" element={<HotelLoginPage />} />
            <Route path="/hotel/onboard" element={<OnboardPropertyPage />} />
            <Route path="/hotel/:slug" element={<PublicHotelPage />} />
            <Route element={<HotelProtectedRoute />}>
              <Route path="/hotel" element={<HotelLayout />}>
                <Route index element={<Navigate to="/hotel/dashboard" replace />} />
                <Route path="dashboard" element={<HotelDashboardOverview />} />
                <Route path="update-rooms" element={<UpdateRoomsPage />} />
                <Route path="update-rates" element={<UpdateRatesPage />} />
                <Route path="property" element={<HotelMyPropertyPage />} />
                <Route path="rooms" element={<HotelRoomsPage />} />
                <Route path="rates" element={<HotelRatesPage />} />
                <Route path="reservations" element={<HotelReservationsPage />} />
                <Route path="guests" element={<HotelGuestsPage />} />
                <Route path="reports" element={<HotelReportsPage />} />
                <Route path="profile" element={<HotelProfilePage />} />
              </Route>
            </Route>

            <Route path="*" element={<Navigate to="/login" replace />} />
          </Routes>
        </Suspense>
      </BrowserRouter>
    </AuthProvider>
  );
}
