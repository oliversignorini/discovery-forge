import { QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { AppShell } from '@/routes/AppShell'
import { Dashboard } from '@/routes/Dashboard'
import { LoginPage } from '@/routes/LoginPage'
import { OpportunityDetail } from '@/routes/OpportunityDetail'
import { OpportunityRegister } from '@/routes/OpportunityRegister'
import { ProtectedRoute } from '@/routes/ProtectedRoute'
import { WorkflowDetail } from '@/routes/WorkflowDetail'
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
                <Route path="workflows/:id" element={<WorkflowDetail />} />
                <Route path="opportunities" element={<OpportunityRegister />} />
                <Route path="opportunities/:id" element={<OpportunityDetail />} />
              </Route>
            </Route>
          </Routes>
        </AuthProvider>
      </BrowserRouter>
    </QueryClientProvider>
  )
}

export default App
