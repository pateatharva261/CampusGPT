import { useAuth } from './context/AuthContext'
import { Spinner } from './components/ui'
import Login from './pages/Login'
import StudentChat from './pages/StudentChat'
import CollegeAdminDashboard, { LockedDashboard } from './pages/CollegeAdminDashboard'
import SuperAdminDashboard from './pages/SuperAdminDashboard'

export default function App() {
  const { profile, setProfile, logout, loading } = useAuth()
  if (loading)
    return (
      <div className="grid h-dvh place-items-center">
        <Spinner />
      </div>
    )
  if (!profile) return <Login />
  if (profile.role === 'college_admin' && profile.verification_status !== 'VERIFIED')
    return <LockedDashboard user={profile} logout={() => logout()} onProfile={setProfile} />
  const View = {
    student: StudentChat,
    college_admin: CollegeAdminDashboard,
    super_admin: SuperAdminDashboard,
  }[profile.role]
  if (!View) return <Login />
  return <View user={profile} logout={() => logout()} />
}
