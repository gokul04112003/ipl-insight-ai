import { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import Sidebar from './Sidebar';
import Navbar from './Navbar';
import SettingsDialog from '../common/SettingsDialog';
import AuthModal from '../common/AuthModal';
import { pageTransitionVariants } from '../../animations/motionVariants';

export default function MainLayout({ pageTitle, children }) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);

  useEffect(() => {
    document.title = `${pageTitle} | IPL INSIGHT`;
  }, [pageTitle]);

  return (
    <div className="flex min-h-dvh text-[var(--text-primary)]">
      <a href="#main-content" className="skip-link visually-hidden">
        Skip to main content
      </a>

      <Sidebar
        mobileOpen={mobileOpen}
        onClose={() => setMobileOpen(false)}
        onOpenSettings={() => setSettingsOpen(true)}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <Navbar
          pageTitle={pageTitle}
          onOpenMobileMenu={() => setMobileOpen(true)}
          onOpenSettings={() => setSettingsOpen(true)}
        />

        <main id="main-content" tabIndex={-1} className="flex-1 focus:outline-none">
          <motion.div
            key={pageTitle}
            variants={pageTransitionVariants}
            initial="initial"
            animate="animate"
            exit="exit"
            className="mx-auto w-full max-w-[1440px] px-4 py-6 sm:px-6 lg:px-8"
          >
            {children}
          </motion.div>
        </main>
      </div>

      <SettingsDialog open={settingsOpen} onClose={() => setSettingsOpen(false)} />
      <AuthModal />
    </div>
  );
}
