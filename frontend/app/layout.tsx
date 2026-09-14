import type { Metadata } from 'next';
import { Inter } from 'next/font/google';
import './globals.css';
import { Providers } from './Providers';
import { Navbar } from '@/components/Navbar';
import { ToastContainer } from '@/components/ToastContainer';

const inter = Inter({ subsets: ['latin'] });

export const metadata: Metadata = {
  title: 'Vazhikaatti_AI — Autonomous Travel Intelligence Platform',
  description: 'Evidence-first, deterministic travel research and itinerary optimization platform powered by multi-agent intelligence.',
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark scroll-smooth">
      <body className={`${inter.className} min-h-screen bg-slate-950 text-slate-100 antialiased selection:bg-sky-500 selection:text-white`}>
        <Providers>
          <div className="relative flex min-h-screen flex-col">
            <Navbar />
            <main className="flex-1">{children}</main>
            <ToastContainer />
          </div>
        </Providers>
      </body>
    </html>
  );
}
