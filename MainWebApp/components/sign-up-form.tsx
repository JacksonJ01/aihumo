"use client";

import { signUpAction } from "@/app/auth/actions";
import { AuthSubmitButton } from "@/components/auth/auth-submit-button";
import { TurnstileField } from "@/components/auth/turnstile-field";
import { initialAuthActionState } from "@/lib/auth-form";
import { cn } from "@/lib/utils";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import Link from "next/link";
import { useActionState } from "react";

export function SignUpForm({ nextPath = "/",
  className,
  ...props
}: React.ComponentPropsWithoutRef<"div"> & { nextPath?: string }) {
  const [state, formAction] = useActionState(signUpAction, initialAuthActionState);


  return (
    <div className={cn("flex flex-col gap-6", className)} {...props}>
      <Card>
        <CardHeader>
          <CardTitle className="text-2xl">Sign up</CardTitle>
          <CardDescription>
            Create your workout profile. Use at least 10 characters with uppercase, lowercase and a number.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form action={formAction}>
            <input type="hidden" name="next" value={nextPath} />
            <div className="flex flex-col gap-6">
              <div className="grid gap-2">
                <Label htmlFor="displayName">Display name</Label>
                <Input id="displayName" name="displayName" autoComplete="nickname" maxLength={60} required />
              </div>
              <div className="grid gap-2">
                <Label htmlFor="email">Email</Label>
                <Input
                  id="email"
                  name="email"
                  type="email"
                  placeholder="m@example.com"
                  required
                  autoComplete="email"
                />
              </div>

              <div className="grid gap-2">
                <Label htmlFor="password">Password</Label>
                <Input
                  id="password"
                  name="password"
                  type="password"
                  required
                  autoComplete="new-password"
                  minLength={10}
                />
              </div>

              <div className="grid gap-2">
                <Label htmlFor="repeat-password">Repeat Password</Label>
                <Input
                  id="repeat-password"
                  name="repeat_password"
                  type="password"
                  required
                  autoComplete="new-password"
                  minLength={10}
                />
              </div>

              <TurnstileField resetSignal={state} />
              {state.status === "error" ? (
                <p role="alert" className="text-sm text-red-500">{state.message}</p>
              ) : null}
              <AuthSubmitButton idleText="Sign up" pendingText="Creating an account..." />
            </div>

            <div className="mt-4 text-center text-sm">
              Already have an account?{" "}
              <Link href={"/auth/login?next=" + encodeURIComponent(nextPath)} className="underline underline-offset-4">
                Login
              </Link>
            </div>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
