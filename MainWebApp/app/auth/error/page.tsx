import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Suspense } from "react";

const ERROR_MESSAGES: Record<string, string> = {
  "invalid-link": "This confirmation link is invalid or has expired. Request a new link and try again.",
  "invalid-request": "This request could not be completed. Please retry from the previous step.",
  "profile-init-failed": "You're signed in, but we couldn't load your profile. Please sign in again to retry. Your saved workouts have not been removed.",
  default: "An unspecified error occurred.",
};

async function ErrorContent({
  searchParams,
}: {
  searchParams: Promise<{ code?: string }>;
}) {
  const params = await searchParams;
  const message = ERROR_MESSAGES[params?.code ?? ""] ?? ERROR_MESSAGES.default;

  return (
    <p className="text-sm text-muted-foreground">
      {message} <a className="underline" href="/auth/login">Return to sign in</a>
    </p>
  );
}

export default function Page({
  searchParams,
}: {
  searchParams: Promise<{ code?: string }>;
}) {
  return (
    <div className="account-page flex min-h-[calc(100svh-80px)] w-full items-center justify-center px-3 py-5 md:p-10">
      <div className="min-w-0 w-full max-w-sm">
        <div className="flex flex-col gap-6">
          <Card>
            <CardHeader>
              <CardTitle className="text-2xl">
                Sorry, something went wrong.
              </CardTitle>
            </CardHeader>
            <CardContent>
              <Suspense
                fallback={
                  <p className="text-sm text-muted-foreground">
                    Loading error details.
                  </p>
                }
              >
                <ErrorContent searchParams={searchParams} />
              </Suspense>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
