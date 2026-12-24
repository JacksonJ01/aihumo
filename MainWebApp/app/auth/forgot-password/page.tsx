import { ForgotPasswordForm } from "@/components/forgot-password-form";

export default function Page() {
  return (
    <div className="account-page flex min-h-[calc(100svh-80px)] w-full items-center justify-center px-3 py-5 md:p-10">
      <div className="min-w-0 w-full max-w-sm">
        <ForgotPasswordForm />
      </div>
    </div>
  );
}
