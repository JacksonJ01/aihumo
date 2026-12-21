import { Suspense } from "react";
import { getSafeAppPath } from "@/lib/utils";
import { SignUpForm } from "@/components/sign-up-form";

type Props = { searchParams: Promise<{ next?: string }> };

async function SignupWithDestination({ searchParams }: Props) {
  return <SignUpForm nextPath={getSafeAppPath((await searchParams).next) ?? "/"} />;
}

export default function Page(props: Props) {
  return (
    <div className="account-page flex min-h-[calc(100svh-80px)] w-full items-center justify-center px-3 py-5 md:p-10">
      <div className="min-w-0 w-full max-w-sm">
        <Suspense fallback={<SignUpForm />}>
          <SignupWithDestination {...props} />
        </Suspense>
      </div>
    </div>
  );
}
