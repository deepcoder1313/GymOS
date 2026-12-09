
function App() {
  return (
    <div className="min-h-screen bg-zinc-950 text-white">
      <aside className="fixed left-0 top-0 h-screen w-64 border-r border-zinc-800 bg-zinc-900 p-6">
        <h1 className="text-2xl font-bold tracking-wide text-lime-400">
          GymOS
        </h1>

        <p className="mt-2 text-sm text-zinc-500">GYM MANAGEMENT</p>

        <nav className="mt-10 space-y-3">
          {["Dashboard", "Members", "Memberships", "Payments", "Attendance", "Expenses", "Reports", "Settings"].map((item) => (
            <div
              key={item}
              className={`rounded-lg px-4 py-3 text-sm ${
                item === "Dashboard"
                  ? "bg-lime-400 font-semibold text-black"
                  : "text-zinc-400 hover:bg-zinc-800 hover:text-white"
              }`}
            >
              {item}
            </div>
          ))}
        </nav>
      </aside>

      <main className="ml-64 p-8">
        <header className="flex items-center justify-between">
          <div>
            <h2 className="text-3xl font-bold">Dashboard</h2>
            <p className="mt-2 text-zinc-400">
              Welcome back! Here's your gym overview.
            </p>
          </div>

          <div className="rounded-lg border border-zinc-700 px-4 py-2 text-sm">
            Admin
          </div>
        </header>

        <section className="mt-10 grid grid-cols-4 gap-5">
          {[
            ["Total Members", "0"],
            ["Active Memberships", "0"],
            ["Monthly Revenue", "₹0"],
            ["Today's Attendance", "0"],
          ].map(([title, value]) => (
            <div key={title} className="rounded-xl border border-zinc-800 bg-zinc-900 p-6">
              <p className="text-sm text-zinc-400">{title}</p>
              <h3 className="mt-4 text-3xl font-bold">{value}</h3>
              <p className="mt-2 text-xs text-lime-400">Gym overview</p>
            </div>
          ))}
        </section>

        <section className="mt-8 rounded-xl border border-zinc-800 bg-zinc-900 p-6">
          <h3 className="text-xl font-semibold">Recent Activity</h3>
          <p className="mt-4 text-sm text-zinc-500">
            No activity yet. Member registrations and payments will appear here.
          </p>
        </section>
      </main>
    </div>
  )
}

export default App
