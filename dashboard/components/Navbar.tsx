'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';

const navItems = [
  { href: '/', label: 'Dashboard' },
  { href: '/analytics', label: 'Analytics' },
  { href: '/heatmap', label: 'Heatmap' },
  { href: '/funnel', label: 'Funnel' },
  { href: '/anomalies', label: 'Anomalies' },
  { href: '/health', label: 'Health' },
  { href: '/admin/debug', label: 'Admin Debug' },
];

export function Navbar() {
  const pathname = usePathname();

  return (
    <div className="purplle-navbar-wrap">
      <nav className="purplle-navbar" aria-label="Primary">
        <div className="purplle-navbar-left">
          <div className="purplle-navbar-logo" aria-hidden="true">
            P
          </div>
          <div className="purplle-navbar-title">
            <div className="purplle-navbar-title-top">Purplle Retail Intelligence</div>
            <div className="purplle-navbar-title-sub">Dashboard</div>
          </div>
        </div>

        <div className="purplle-navbar-right">
          {navItems.map((item) => {
            const active = item.href === '/' ? pathname === '/' : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`purplle-nav-item ${active ? 'active' : ''}`}
                aria-current={active ? 'page' : undefined}
              >
                <span>{item.label}</span>
                <span className="purplle-nav-underline" aria-hidden="true" />
              </Link>
            );
          })}
        </div>
      </nav>
    </div>
  );
}

