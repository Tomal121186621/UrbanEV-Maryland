#!/bin/bash
# Seven-day baseline with the full fleet (148,302 owners, full charger file, flow and storage capacity 1.0); same jar,
# flags and two 50-iteration stages as the 25% baseline. Waits for memory, holds the batch at 3 runs meanwhile.
cd "$(dirname "$0")"; J=../../../tools/jdk-17.0.19+10/bin/java; R=output/runs_2026; L=$R/w_baseline_100pct_chain.log
# 2026-12-17 (user decision): this chain goes to the end of the queue. It waits here while week_hold_100.txt exists. The hold
# lifts by itself once the scheduler has finished every run and no simulation is running, or when the file is removed.
[ -f week_hold_100.txt ] && echo "[held] full-fleet baseline moved to the end of the queue $(date)" >> $L
while [ -f week_hold_100.txt ]; do
  if tail -n 3 $R/week_launcher.log | grep -q '\[week\] ALL COMPLETE' && [ "$(ps -C java --no-headers | wc -l)" -eq 0 ]; then rm -f week_hold_100.txt; break; fi
  sleep 600
done
echo "[released] $(date)" >> $L
echo 3 > week_workers.txt
until [ "$(ps -C java --no-headers | wc -l)" -le 3 ] && [ "$(awk '/MemAvailable/{print int($2/1048576)}' /proc/meminfo)" -ge 68 ]; do sleep 60; done
for n in w_gasfb4_baseline_100pct w_gasfb4b_baseline_100pct; do
  [ -f $R/$n/output_plans.xml.gz ] && continue
  echo "[start] $n $(date)" >> $L
  $J -DhomeTouPricing=false -DdwellAtValueOfTime=true -DbevEmergencyFastCharge=true -DemergencyDcKw=75 -DbetaMoneyFromValueOfTime=true \
     -Dlog4j2.configurationFile=log4j2_quiet.xml --add-opens java.base/java.lang=ALL-UNNAMED --add-opens java.base/java.util=ALL-UNNAMED \
     --add-opens java.base/java.lang.reflect=ALL-UNNAMED --add-opens java.base/java.nio=ALL-UNNAMED --add-opens java.base/sun.nio.ch=ALL-UNNAMED \
     -Xmx60g -cp ../../target/UrbanEV-Maryland-1.0-md4.jar se.umd.MdEVMain config_$n.xml > $R/${n}_launch.log 2>&1 &
  P=$!
  while kill -0 $P 2>/dev/null; do
    last=$(ls $R/$n/ITERS 2>/dev/null | sed 's/it\.//' | sort -n | tail -1)
    for f in $R/$n/ITERS/it.*/*.charger_occupancy_absolute.xy.gz; do [ -f "$f" ] || continue
      k=$(basename "$(dirname "$f")" | sed 's/it\.//'); [ "$k" = 25 ] || [ "$k" = 50 ] || [ "$k" -ge "$last" ] || rm -f "$f"; done
    sleep 240
  done
  if [ -f $R/$n/output_plans.xml.gz ]; then echo "[done] $n $(date)" >> $L; else echo "[fail] $n $(date)" >> $L; break; fi
done
echo 6 > week_workers.txt; echo "[chain end] $(date)" >> $L
