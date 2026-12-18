import { Suspense, lazy } from 'react'
import { BrowserRouter, Route, Routes } from 'react-router-dom'

import { AppShell } from '@/components/layout/AppShell'
import { LoadingLine } from '@/components/ui/feedback'
import { AgentsPage } from '@/pages/AgentsPage'
import { ArtifactsPage } from '@/pages/ArtifactsPage'
import { CollaborationPage } from '@/pages/CollaborationPage'
import { ConnectorPage } from '@/pages/ConnectorPage'
import { ContextPage } from '@/pages/ContextPage'
import { DashboardPage } from '@/pages/DashboardPage'
import { EvidencePage } from '@/pages/EvidencePage'
import { GoalPage } from '@/pages/GoalPage'
import { GovernancePage } from '@/pages/GovernancePage'
import { ModuleMapPage } from '@/pages/ModuleMapPage'
import { NotFoundPage } from '@/pages/NotFoundPage'
import { ReportsPage } from '@/pages/ReportsPage'
import { SettingsPage } from '@/pages/SettingsPage'
import { TaskDetailPage } from '@/pages/TaskDetailPage'
import { TasksPage } from '@/pages/TasksPage'
import { TrendsPage } from '@/pages/TrendsPage'
import { VerificationPage } from '@/pages/VerificationPage'

// The two graph pages pull in React Flow. Splitting them keeps the first paint
// of the task-centric pages light.
const WorkflowPage = lazy(() =>
  import('@/pages/WorkflowPage').then((module) => ({ default: module.WorkflowPage })),
)
const ConstellationPage = lazy(() =>
  import('@/pages/ConstellationPage').then((module) => ({ default: module.ConstellationPage })),
)

function GraphFallback() {
  return <LoadingLine />
}

export default function App() {
  return (
    <BrowserRouter>
      <AppShell>
        <Routes>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/goal" element={<GoalPage />} />
          <Route path="/governance" element={<GovernancePage />} />
          <Route path="/tasks" element={<TasksPage />} />
          <Route path="/tasks/:taskId" element={<TaskDetailPage />} />
          <Route path="/agents" element={<AgentsPage />} />
          <Route path="/collaboration" element={<CollaborationPage />} />
          <Route path="/connectors" element={<ConnectorPage />} />
          <Route path="/verification" element={<VerificationPage />} />
          <Route path="/evidence" element={<EvidencePage />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="/reports/:taskId" element={<ReportsPage />} />
          <Route
            path="/workflow"
            element={
              <Suspense fallback={<GraphFallback />}>
                <WorkflowPage />
              </Suspense>
            }
          />
          <Route path="/context" element={<ContextPage />} />
          <Route path="/artifacts" element={<ArtifactsPage />} />
          <Route
            path="/constellation"
            element={
              <Suspense fallback={<GraphFallback />}>
                <ConstellationPage />
              </Suspense>
            }
          />
          <Route path="/trends" element={<TrendsPage />} />
          <Route path="/module-map" element={<ModuleMapPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </AppShell>
    </BrowserRouter>
  )
}
