import { LayoutDashboard, LogOut, Plus, Settings } from "lucide-react";
import Backdrop from "./Backdrop";
import { useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { Button, ConfirmDialog } from "./ui";

export function Logo() {
  return (
    <Link to="/" className="group flex items-center gap-2.5 text-lg font-semibold tracking-tight">
      <img src="/favicon.svg" alt="" className="h-8 w-8 rounded-full shadow-[0_0_16px_-2px_var(--neon-cyan)] transition-shadow group-hover:shadow-[0_0_22px_var(--neon-cyan)]" />
      <span className="gradient-text">PartsPilot</span>
    </Link>
  );
}

const navClass = ({ isActive }: { isActive: boolean }) =>
  `inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-sm font-medium transition-all ${
    isActive
      ? "bg-primary-soft text-text shadow-[inset_0_0_0_1px_color-mix(in_srgb,var(--neon-blue)_45%,transparent),0_0_16px_-6px_var(--neon-blue)]"
      : "text-muted hover:bg-white/5 hover:text-text"
  }`;

export default function Layout() {
  const { user, signOut } = useAuth();
  const navigate = useNavigate();
  const [confirmOut, setConfirmOut] = useState(false);
  const [signingOut, setSigningOut] = useState(false);

  const handleSignOut = async () => {
    setSigningOut(true);
    await signOut();
    setSigningOut(false);
    setConfirmOut(false);
    navigate("/login", { replace: true });
  };

  return (
    <div className="min-h-screen">
      <Backdrop />
      <header className="sticky top-0 z-40 border-b border-border bg-[#081129]/75 backdrop-blur-xl">
        <div className="mx-auto flex h-14 max-w-6xl items-center gap-4 px-4">
          <Logo />
          <nav className="flex items-center gap-1" aria-label="Main">
            <NavLink to="/" end className={navClass}>
              <LayoutDashboard className="h-4 w-4" aria-hidden /> <span className="hidden sm:inline">Reviews</span>
            </NavLink>
            <NavLink to="/settings" className={navClass}>
              <Settings className="h-4 w-4" aria-hidden /> <span className="hidden sm:inline">Settings</span>
            </NavLink>
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <Button variant="primary" size="sm" onClick={() => navigate("/reviews/new")} aria-label="New review">
              <Plus className="h-4 w-4" aria-hidden /> <span className="hidden sm:inline">New review</span>
            </Button>
            <span className="hidden max-w-40 truncate text-sm text-muted md:inline" title={user?.email}>
              {user?.full_name}
            </span>
            <Button variant="ghost" size="sm" onClick={() => setConfirmOut(true)} aria-label="Sign out">
              <LogOut className="h-4 w-4" aria-hidden /> <span className="hidden sm:inline">Sign out</span>
            </Button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-8">
        <Outlet />
      </main>
      <ConfirmDialog
        open={confirmOut}
        title="Sign out?"
        message="You'll need your email and password to sign back in."
        confirmLabel="Sign out"
        loading={signingOut}
        onConfirm={handleSignOut}
        onClose={() => setConfirmOut(false)}
      />
    </div>
  );
}
