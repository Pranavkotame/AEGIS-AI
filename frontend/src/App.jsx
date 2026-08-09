import { Routes, Route } from "react-router-dom";
import Layout from "./components/Layout";
import Dashboard from "./pages/Dashboard";
import TargetIntelligence from "./pages/TargetIntelligence";
import LiveScan from "./pages/LiveScan";
import Timeline from "./pages/Timeline";
import Findings from "./pages/Findings";
import Retest from "./pages/Retest";
import History from "./pages/History";
import Reports from "./pages/Reports";
import Settings from "./pages/Settings";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="targets" element={<TargetIntelligence />} />
        <Route path="live" element={<LiveScan />} />
        <Route path="timeline" element={<Timeline />} />
        <Route path="findings" element={<Findings />} />
        <Route path="retest" element={<Retest />} />
        <Route path="history" element={<History />} />
        <Route path="reports" element={<Reports />} />
        <Route path="settings" element={<Settings />} />
      </Route>
    </Routes>
  );
}
