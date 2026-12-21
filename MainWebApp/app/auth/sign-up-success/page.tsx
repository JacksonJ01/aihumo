import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

export default function Page() {
  return (
    <div className="account-page flex min-h-[calc(100svh-80px)] w-full items-center justify-center px-3 py-5 md:p-10">
      <div className="min-w-0 w-full max-w-sm">
        <div className="flex flex-col gap-6">
          <Card>
            <CardHeader>
              <CardTitle className="text-2xl">
                Thank you for signing up!
              </CardTitle>
              <CardDescription>Check your email to confirm</CardDescription>
            </CardHeader>
            <CardContent>
              <p className="text-sm text-muted-foreground">
                Open the latest confirmation link in the browser you used to sign up. Already registered? <a className="underline" href="/auth/login">Sign in with your email</a>.
              </p>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
