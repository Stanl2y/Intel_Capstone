import './globals.css';
import type { Metadata } from 'next';
import { Noto_Sans_KR, Plus_Jakarta_Sans } from 'next/font/google';

const noto = Noto_Sans_KR({
  subsets: ['latin'],
  variable: '--font-korean',
  weight: ['400', '500', '700'],
});

const jakarta = Plus_Jakarta_Sans({
  subsets: ['latin'],
  variable: '--font-display',
  weight: ['500', '700', '800'],
});

export const metadata: Metadata = {
  title: 'Capstone AI Eval - Professor Console',
  description: 'Professor setup and PDF upload MVP',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ko">
      <body className={`${noto.variable} ${jakarta.variable}`}>{children}</body>
    </html>
  );
}
