2026-12-13 09:14 +09:00 #18 Resolved MEM hang. Original --ext-mib 15 failed before EXEC. Restoring 10C00h-10FFFh after each legacy make fixed it in isolation. Runner now avoids that scratch stack.
