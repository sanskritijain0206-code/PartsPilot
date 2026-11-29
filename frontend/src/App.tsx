import React, { useState, useEffect } from 'react';
import { Navbar } from './components/Navbar';
import { DashboardPage } from './pages/DashboardPage';
import { InventoryPage } from './pages/InventoryPage';
import { DiscoverProjectsPage } from './pages/DiscoverProjectsPage';
import { ProjectDetailPage } from './pages/ProjectDetailPage';
import { SavedProjectsPage } from './pages/SavedProjectsPage';
import { NewReviewPage } from './pages/NewReviewPage';
import { ReviewsListPage } from './pages/ReviewsListPage';
import { ReviewDetailPage } from './pages/ReviewDetailPage';
import { apiService } from './services/api';

export function App() {
  const [currentTab, setCurrentTab] = useState<string>('dashboard');
  const [selectedReviewId, setSelectedReviewId] = useState<string | null>(null);
  const [selectedProjectId, setSelectedProjectId] = useState<string | null>(null);
  const [inventoryCount, setInventoryCount] = useState<number>(0);

  const refreshInventoryCount = async () => {
    try {
      const inv = await apiService.getInventory();
      setInventoryCount(inv.length);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    refreshInventoryCount();
    // Check initial hash
    const handleHash = () => {
      const hash = window.location.hash.replace('#', '');
      if (hash.startsWith('project/')) {
        const id = hash.replace('project/', '');
        setSelectedProjectId(id);
        setCurrentTab('project-detail');
      } else if (hash.startsWith('detail/')) {
        const id = hash.replace('detail/', '');
        setSelectedReviewId(id);
        setCurrentTab('detail');
      } else if (hash === 'inventory') {
        setCurrentTab('inventory');
      } else if (hash === 'discover') {
        setCurrentTab('discover');
      } else if (hash === 'my-projects') {
        setCurrentTab('my-projects');
      } else if (hash === 'reviews') {
        setCurrentTab('reviews');
      } else if (hash === 'new') {
        setCurrentTab('new');
      } else {
        setCurrentTab('dashboard');
      }
    };

    handleHash();
    window.addEventListener('hashchange', handleHash);
    return () => window.removeEventListener('hashchange', handleHash);
  }, []);

  const handleNavigate = (tab: string, id?: string) => {
    if (tab === 'project-detail' && id) {
      setSelectedProjectId(id);
      setCurrentTab('project-detail');
      window.location.hash = `project/${id}`;
    } else if (tab === 'detail' && id) {
      setSelectedReviewId(id);
      setCurrentTab('detail');
      window.location.hash = `detail/${id}`;
    } else {
      setSelectedProjectId(null);
      setSelectedReviewId(null);
      setCurrentTab(tab);
      window.location.hash = tab === 'dashboard' ? '' : tab;
    }
    refreshInventoryCount();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col font-sans">
      <Navbar
        currentTab={currentTab}
        onNavigate={handleNavigate}
        inventoryCount={inventoryCount}
      />

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-6">
        {currentTab === 'dashboard' && <DashboardPage onNavigate={handleNavigate} />}
        {currentTab === 'inventory' && (
          <InventoryPage
            onNavigate={handleNavigate}
            onInventoryUpdated={refreshInventoryCount}
          />
        )}
        {currentTab === 'discover' && <DiscoverProjectsPage onNavigate={handleNavigate} />}
        {currentTab === 'project-detail' && selectedProjectId && (
          <ProjectDetailPage
            projectId={selectedProjectId}
            onBack={() => handleNavigate('discover')}
          />
        )}
        {currentTab === 'my-projects' && <SavedProjectsPage onNavigate={handleNavigate} />}
        {currentTab === 'reviews' && <ReviewsListPage onNavigate={handleNavigate} />}
        {currentTab === 'new' && <NewReviewPage onNavigate={handleNavigate} />}
        {currentTab === 'detail' && selectedReviewId && (
          <ReviewDetailPage reviewId={selectedReviewId} onNavigate={handleNavigate} />
        )}
      </main>

      <footer className="border-t border-slate-900 bg-slate-950 py-8 text-xs text-slate-500 text-center">
        <div className="max-w-7xl mx-auto px-4 flex flex-col sm:flex-row items-center justify-between gap-4">
          <div className="flex items-center space-x-2">
            <span className="font-bold text-slate-300">PartsPilot</span>
            <span>·</span>
            <span>Agentic AI Hardware Project Discovery &amp; Verification Platform</span>
          </div>
          <div>
            Course: Agentic AI (AI-IA) · Team Loop Lab: <span className="text-slate-300 font-medium">Sanskriti Jain</span> &amp; <span className="text-slate-300 font-medium">Bikash Jha</span>
          </div>
        </div>
      </footer>
    </div>
  );
}
export default App;
