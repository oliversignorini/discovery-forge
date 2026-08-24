import { QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { AppShell } from '@/routes/AppShell'
import { Dashboard } from '@/routes/Dashboard'
import { LoginPage } from '@/routes/LoginPage'
import { OpportunityCreate } from '@/routes/OpportunityCreate'
import { OpportunityDetail } from '@/routes/OpportunityDetail'
import { OpportunityEdit } from '@/routes/OpportunityEdit'
import { OpportunityRegister } from '@/routes/OpportunityRegister'
import { ProtectedRoute } from '@/routes/ProtectedRoute'
import { ReviewQueue } from '@/routes/ReviewQueue'
import { WorkflowCreate } from '@/routes/WorkflowCreate'
import { WorkflowDetail } from '@/routes/WorkflowDetail'
import { WorkflowEdit } from '@/routes/WorkflowEdit'
import { WorkflowList } from '@/routes/WorkflowList'
import { AuthProvider } from '@/lib/auth-context'
import { queryClient } from '@/lib/query-client'

function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AuthProvider>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route element={<ProtectedRoute />}>
              <Route element={<AppShell />}>
                <Route index element={<Dashboard />} />
                <Route path="workflows" element={<WorkflowList />} />
                <Route path="workflows/new" element={<WorkflowCreate />} />
                <Route path="workflows/:id" element={<WorkflowDetail />} />
                <Route path="workflows/:id/edit" element={<WorkflowEdit />} />
                <Route path="opportunities" element={<OpportunityRegister />} />
                <Route path="opportunities/new" element={<OpportunityCreate />} />
                <Route path="opportunities/:id" element={<OpportunityDetail />} />
                <Route path="opportunities/:id/edit" element={<OpportunityEdit />} />
                <Route path="review" element={<ReviewQueue />} />
              </Route>
            </Route>
          </Routes>
        </AuthProvider>
      </BrowserRouter>
    </QueryClientProvider>
  )
}

export default App
