---- MODULE Authority ----
\* TLA+ adapter example: temporal authority (FVG-04) and delegation (FVG-05).
EXTENDS Naturals

CONSTANTS Cap, Expiry
VARIABLES spent, revoked, now

Init == spent = 0 /\ revoked = FALSE /\ now = 0

Reserve(amount) ==
    /\ ~revoked
    /\ now < Expiry
    /\ spent + amount <= Cap
    /\ spent' = spent + amount
    /\ UNCHANGED <<revoked, now>>

Revoke == revoked' = TRUE /\ UNCHANGED <<spent, now>>
Tick == now' = now + 1 /\ UNCHANGED <<spent, revoked>>

Next == (\E amount \in 0..Cap : Reserve(amount)) \/ Revoke \/ Tick

\* FVG-06 atomicity invariant: aggregate never exceeds the cap.
CapInvariant == spent <= Cap
====
