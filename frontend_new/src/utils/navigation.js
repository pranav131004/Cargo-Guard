// Single source of the app's navigation (sidebar and header search).
import {
  ClipboardList,
  Boxes,
  Container,
  HelpCircle,
  History,
  LayoutDashboard,
  ScanSearch,
} from "lucide-react";

// Order follows the inspection workflow: containers -> monitoring ->
// inspection cases -> X-ray analysis -> decisions.
export const NAV_ITEMS = [
  { label: "Dashboard", description: "Alerts, inspections and container overview", to: "/", icon: LayoutDashboard },
  { label: "Containers", description: "Registered containers and their live status", to: "/containers", icon: Boxes },
  { label: "Smart Container", description: "Live sensor monitoring of a container", to: "/smart-container", icon: Container },
  { label: "Inspections", description: "Inspection cases and their progress", to: "/inspections", icon: ClipboardList },
  { label: "Analyze X-ray", description: "Guided inspection: invoice, origin and destination X-ray", to: "/analyze", icon: ScanSearch },
  { label: "History", description: "Officer decisions and saved inspection results", to: "/history", icon: History },
  { label: "Help", description: "How the inspection workflow works", to: "/help", icon: HelpCircle },
];

// Also reachable from the header menu, so only listed in search
export const SEARCH_ITEMS = [
  ...NAV_ITEMS,
  { label: "Officer Profile", description: "Your officer account", to: "/profile" },
];
