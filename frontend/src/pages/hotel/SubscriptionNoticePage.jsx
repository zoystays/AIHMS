import React from 'react';
import { AlertTriangle, LogOut } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';

export default function SubscriptionNoticePage() {
  const { user, logout } = useAuth();
  const sub = user?.subscription;

  return (
    <div className="min-h-screen flex items-center justify-center bg-[#F7F9FC] px-4">
      <div className="max-w-md w-full rounded-2xl border border-amber-200 bg-white p-8 shadow-sm text-center space-y-5">
        <div className="w-12 h-12 mx-auto rounded-full bg-amber-50 border border-amber-200 flex items-center justify-center text-amber-600">
          <AlertTriangle className="w-6 h-6" />
        </div>
        <div className="space-y-2">
          <h1 className="text-lg font-bold text-slate-900">Subscription Inactive</h1>
          <p className="text-sm text-slate-600 leading-relaxed">
            Your hotel subscription is not active. Please contact the Super Admin to activate or renew your subscription.
          </p>
        </div>
        {sub && (
          <div className="rounded-xl bg-slate-50 border border-slate-200 p-3 text-xs text-slate-600 space-y-1">
            <div>
              Status: <span className="font-semibold uppercase text-slate-800">{sub.status || 'inactive'}</span>
            </div>
            {sub.expiry_date && (
              <div>
                Expiry Date: <span className="font-semibold text-slate-800">{sub.expiry_date}</span>
              </div>
            )}
          </div>
        )}
        <button
          type="button"
          onClick={() => logout()}
          className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-slate-800"
        >
          <LogOut className="w-4 h-4" />
          <span>Logout</span>
        </button>
      </div>
    </div>
  );
}
