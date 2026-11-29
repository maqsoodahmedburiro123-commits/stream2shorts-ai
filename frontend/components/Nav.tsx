import Link from 'next/link';

const links = [
  { href: '/', label: 'Dashboard' },
  { href: '/new', label: 'New run' },
  { href: '/queue', label: 'Queue' },
  { href: '/exports', label: 'Exports' },
  { href: '/settings', label: 'Settings' },
  { href: '/keys', label: 'Keys' },
];

export default function Nav() {
  return (
    <header className="mb-4">
      <div className="flex items-center justify-between py-3">
        <Link href="/" className="flex items-center gap-2.5">
          <span className="grid h-10 w-10 place-items-center rounded-2xl bg-grape text-lg font-black text-white shadow-lg shadow-grape/40">
            S2
          </span>
          <span>
            <span className="block text-lg font-extrabold leading-none">Stream2Shorts</span>
            <span className="block text-xs text-mute">AI clip studio · local-first</span>
          </span>
        </Link>
        <Link href="/new" className="btn-primary !min-h-[44px] !px-4 !py-2.5 text-sm">
          + New
        </Link>
      </div>
      <nav className="scrollbar-none -mx-1 flex gap-1 overflow-x-auto pb-1">
        {links.map((l) => (
          <Link
            key={l.href}
            href={l.href}
            className="whitespace-nowrap rounded-full px-4 py-2 text-sm font-medium text-mute hover:bg-card hover:text-ink"
          >
            {l.label}
          </Link>
        ))}
      </nav>
    </header>
  );
}
