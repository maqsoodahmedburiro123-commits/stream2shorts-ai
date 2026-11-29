import type { Metadata, Viewport } from 'next';
import Nav from '@/components/Nav';
import NoticeBar from '@/components/NoticeBar';
import { COPYRIGHT_NOTICE } from '@/lib/utils';
import './globals.css';
import SWRegister from '@/components/SWRegister';

export const metadata: Metadata = {
  title: 'Stream2Shorts AI',
  description: 'Turn long videos and streams into viral vertical shorts. Local-first AI.',
  manifest: '/manifest.webmanifest',
  appleWebApp: { capable: true, statusBarStyle: 'black-translucent', title: 'Stream2Shorts' },
};

export const viewport: Viewport = {
  themeColor: '#07060b',
  width: 'device-width',
  initialScale: 1,
  maximumScale: 1,
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="bg-base text-ink min-h-screen antialiased">
        <SWRegister />
        <div className="mx-auto max-w-3xl px-4 pb-28 pt-4">
          <Nav />
          <NoticeBar text={COPYRIGHT_NOTICE} />
          {children}
        </div>
      </body>
    </html>
  );
}
