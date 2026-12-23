import { useState } from 'react';
import { BedDouble, IndianRupee } from 'lucide-react';
import { HotelRoomsPage, HotelRatesPage } from './HotelPortalPages';

export default function HotelRoomsRatesPage() {
  const [activeSection, setActiveSection] = useState('rooms');

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2 border-b border-gray-200 bg-white px-4 pt-3">
        <button
          type="button"
          onClick={() => setActiveSection('rooms')}
          className={`inline-flex items-center gap-2 px-4 py-2.5 text-sm font-medium border-b-2 transition-colors cursor-pointer ${
            activeSection === 'rooms'
              ? 'border-[#0E63C6] text-[#0E63C6]'
              : 'border-transparent text-gray-500 hover:text-gray-800'
          }`}
        >
          <BedDouble className="w-4 h-4" />
          <span>Rooms</span>
        </button>
        <button
          type="button"
          onClick={() => setActiveSection('rates')}
          className={`inline-flex items-center gap-2 px-4 py-2.5 text-sm font-medium border-b-2 transition-colors cursor-pointer ${
            activeSection === 'rates'
              ? 'border-[#0E63C6] text-[#0E63C6]'
              : 'border-transparent text-gray-500 hover:text-gray-800'
          }`}
        >
          <IndianRupee className="w-4 h-4" />
          <span>Rates</span>
        </button>
      </div>

      <div className="overflow-hidden">
        <div
          className={`flex w-[200%] transition-transform duration-300 ease-in-out ${
            activeSection === 'rates' ? '-translate-x-1/2' : 'translate-x-0'
          }`}
        >
          <div className="w-1/2 shrink-0">
            <HotelRoomsPage />
          </div>
          <div className="w-1/2 shrink-0">
            <HotelRatesPage />
          </div>
        </div>
      </div>
    </div>
  );
}
