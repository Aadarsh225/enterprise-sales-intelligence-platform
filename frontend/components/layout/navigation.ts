import {
  ChartNoAxesCombined,
  LayoutDashboard,
  Package,
  Settings,
  ShoppingCart,
  Users,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  name: string;
  href: string;
  icon: LucideIcon;
  description: string;
}

export const workspaceNavigation: NavItem[] = [
  { name: "Dashboard", href: "/", icon: LayoutDashboard, description: "Welcome back to NexaSales" },
  { name: "Customers", href: "/customers", icon: Users, description: "Manage customer records" },
  { name: "Products", href: "/products", icon: Package, description: "Manage the product catalogue" },
  { name: "Orders", href: "/orders", icon: ShoppingCart, description: "Create and track orders" },
  { name: "Analytics", href: "/analytics", icon: ChartNoAxesCombined, description: "Sales analytics" },
];

export const preferenceNavigation: NavItem[] = [
  { name: "Settings", href: "/settings", icon: Settings, description: "Account and preferences" },
];

export function isActive(pathname: string, href: string): boolean {
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`);
}

export function currentNavItem(pathname: string): NavItem {
  return (
    [...workspaceNavigation, ...preferenceNavigation].find((item) => isActive(pathname, item.href)) ??
    workspaceNavigation[0]
  );
}
