import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { AppShell } from './components/AppShell';
import { DayProvider } from './context/DayContext';
import { LanguageProvider } from './context/LanguageContext';
import { RoleProvider } from './context/RoleContext';
import { ThemeProvider } from './context/ThemeContext';
import { BusDetailPage } from './pages/BusDetailPage';
import { BusesPage } from './pages/BusesPage';
import { DriverReportPage } from './pages/DriverReportPage';
import { GovernancePage } from './pages/GovernancePage';
import { HelpPage } from './pages/HelpPage';
import { IncidentsPage } from './pages/IncidentsPage';
import { ModelPerformancePage } from './pages/ModelPerformancePage';
import { OverviewPage } from './pages/OverviewPage';
import { RoleChooserPage } from './pages/RoleChooserPage';
import { RoutesPage } from './pages/RoutesPage';
import { TodayPage } from './pages/TodayPage';

export function App() {
  return (
    <LanguageProvider>
      <ThemeProvider>
        <RoleProvider>
          <DayProvider>
            <BrowserRouter>
              <Routes>
                <Route element={<AppShell />}>
                  <Route path="/" element={<RoleChooserPage />} />
                  <Route path="/today" element={<TodayPage />} />
                  <Route path="/overview" element={<OverviewPage />} />
                  <Route path="/buses" element={<BusesPage />} />
                  <Route path="/buses/:busId" element={<BusDetailPage />} />
                  <Route path="/routes" element={<RoutesPage />} />
                  <Route path="/report" element={<DriverReportPage />} />
                  <Route path="/incidents" element={<IncidentsPage />} />
                  <Route path="/help" element={<HelpPage />} />
                  <Route path="/model" element={<ModelPerformancePage />} />
                  <Route path="/governance" element={<GovernancePage />} />
                </Route>
              </Routes>
            </BrowserRouter>
          </DayProvider>
        </RoleProvider>
      </ThemeProvider>
    </LanguageProvider>
  );
}
