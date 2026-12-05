
import { ArrowUpRight } from "lucide-react";

const orders = [
  {
    id: "ORD-1001",
    customer: "John Smith",
    product: "Premium Laptop",
    date: "Dec 01, 2026",
    amount: "$2,450",
    status: "Completed",
  },
  {
    id: "ORD-1002",
    customer: "Sarah Johnson",
    product: "Wireless Headphones",
    date: "Dec 02, 2026",
    amount: "$350",
    status: "Processing",
  },
  {
    id: "ORD-1003",
    customer: "Michael Brown",
    product: "Smart Watch",
    date: "Dec 03, 2026",
    amount: "$620",
    status: "Pending",
  },
  {
    id: "ORD-1004",
    customer: "Emily Davis",
    product: "Office Monitor",
    date: "Dec 04, 2026",
    amount: "$890",
    status: "Completed",
  },
];

const statusStyles: Record<string, string> = {
  Completed: "bg-green-100 text-green-700",
  Processing: "bg-blue-100 text-blue-700",
  Pending: "bg-amber-100 text-amber-700",
};

export default function RecentOrders() {
  return (
    <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
      <div className="p-6 flex items-center justify-between">
        <div>
          <h3 className="text-lg font-bold text-slate-900">
            Recent Orders
          </h3>
          <p className="text-sm text-slate-500 mt-1">
            Latest customer transactions
          </p>
        </div>

        <button className="flex items-center gap-1 text-sm text-blue-600 font-medium">
          View All
          <ArrowUpRight size={16} />
        </button>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left">
          <thead className="bg-slate-50 text-xs uppercase text-slate-500">
            <tr>
              <th className="px-6 py-4">Order ID</th>
              <th className="px-6 py-4">Customer</th>
              <th className="px-6 py-4">Product</th>
              <th className="px-6 py-4">Date</th>
              <th className="px-6 py-4">Amount</th>
              <th className="px-6 py-4">Status</th>
            </tr>
          </thead>

          <tbody className="divide-y divide-slate-100">
            {orders.map((order) => (
              <tr key={order.id} className="hover:bg-slate-50">
                <td className="px-6 py-4 text-sm font-semibold text-slate-800">
                  {order.id}
                </td>

                <td className="px-6 py-4 text-sm text-slate-700">
                  {order.customer}
                </td>

                <td className="px-6 py-4 text-sm text-slate-600">
                  {order.product}
                </td>

                <td className="px-6 py-4 text-sm text-slate-500">
                  {order.date}
                </td>

                <td className="px-6 py-4 text-sm font-semibold text-slate-800">
                  {order.amount}
                </td>

                <td className="px-6 py-4">
                  <span
                    className={`px-3 py-1 rounded-full text-xs font-medium ${statusStyles[order.status]}`}
                  >
                    {order.status}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
