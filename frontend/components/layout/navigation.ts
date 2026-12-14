import {
  Building2,
  Goal,
  Activity,
  History,
  IdCard,
  ChartNoAxesCombined,
  FileText,
  FileUp,
  ShieldCheck,
  CreditCard,
  LayoutDashboard,
  Lightbulb,
  Package,
  Tags,
  Truck,
  Warehouse,
  Settings,
  ShoppingCart,
  Users,
  UsersRound,
  UserCog,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  name: string;
  href: string;
  icon: LucideIcon;
  description: string;
  /** Only shown to users holding one of these roles (a UI hint; the API enforces access). */
  roles?: readonly string[];
}

export const workspaceNavigation: NavItem[] = [
  { name: "Dashboard", href: "/", icon: LayoutDashboard, description: "Welcome back to NexaSales" },
  { name: "Customers", href: "/customers", icon: Users, description: "Manage customer records" },
  { name: "Products", href: "/products", icon: Package, description: "Manage the product catalogue" },
  { name: "Categories", href: "/categories", icon: Tags, description: "Group products into categories" },
  { name: "Suppliers", href: "/suppliers", icon: Truck, description: "Manage product suppliers" },
  { name: "Inventory", href: "/inventory", icon: Warehouse, description: "Stock levels and movements" },
  { name: "Orders", href: "/orders", icon: ShoppingCart, description: "Create and track orders" },
  { name: "Payments", href: "/payments", icon: CreditCard, description: "Payments received and pending" },
  { name: "Employees", href: "/employees", icon: IdCard, description: "People and salespeople" },
  { name: "Departments", href: "/departments", icon: Building2, description: "Teams in your organization" },
  { name: "Sales targets", href: "/targets", icon: Goal, description: "Monthly targets and progress" },
  { name: "Analytics", href: "/analytics", icon: ChartNoAxesCombined, description: "Sales analytics" },
  { name: "Customer segments", href: "/analytics/segments", icon: UsersRound, description: "Recency, frequency and spend scores" },
  { name: "Reports", href: "/reports", icon: FileText, description: "Downloadable sales, customer and stock reports" },
  { name: "Insights", href: "/insights", icon: Lightbulb, description: "Forecasts, churn risk and unusual activity" },
  { name: "Data quality", href: "/data-quality", icon: ShieldCheck, description: "Checks on your business data", roles: ["ADMIN", "MANAGER", "ANALYST"] },
  { name: "Data import", href: "/data-import", icon: FileUp, description: "Load customers and products from CSV", roles: ["ADMIN", "MANAGER"] },
];

export const preferenceNavigation: NavItem[] = [
  { name: "Settings", href: "/settings", icon: Settings, description: "Account and access" },
  { name: "Users", href: "/users", icon: UserCog, description: "Accounts, roles and access", roles: ["ADMIN"] },
  { name: "Audit log", href: "/audit", icon: History, description: "Who changed what, and when", roles: ["ADMIN"] },
  { name: "System status", href: "/system", icon: Activity, description: "API health and request metrics", roles: ["ADMIN"] },
];

/** The items this user may see: role-restricted items are hidden from everyone else. */
export function visibleTo(items: NavItem[], roles: readonly string[] | undefined): NavItem[] {
  return items.filter((item) => !item.roles || item.roles.some((role) => (roles ?? []).includes(role)));
}

function matches(pathname: string, href: string): boolean {
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`);
}

/** The most specific matching item is active: /analytics/segments highlights "Customer segments", not "Analytics". */
export function isActive(pathname: string, href: string): boolean {
  if (!matches(pathname, href)) return false;
  return ![...workspaceNavigation, ...preferenceNavigation].some(
    (item) => item.href.length > href.length && matches(pathname, item.href),
  );
}

export function currentNavItem(pathname: string): NavItem {
  return (
    [...workspaceNavigation, ...preferenceNavigation].find((item) => isActive(pathname, item.href)) ??
    workspaceNavigation[0]
  );
}
