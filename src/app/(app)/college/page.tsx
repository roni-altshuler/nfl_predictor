import { redirect } from 'next/navigation'
import { collegeYears } from '@/lib/server/college'

export default function CollegeHome() {
  redirect('/college/' + collegeYears[0])
}
