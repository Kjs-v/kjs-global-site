'use client';
// Users > User Creation Form. × at the top right goes back to Users, asking "Leave anyway?" first while the form
// is half filled (22 Dec).
import CloseBar from '@/shared/ui/CloseBar';
import UserForm from '@/features/users/UserForm';

export default function NewUserPage() {
  return (
    <div className="space-y-5">
      <CloseBar title="User Creation Form" backLabel="Users" backTo="/admin/users" />
      <UserForm />
    </div>
  );
}
