#!/bin/bash
# Seven-day baseline on the measured-speed network (original model jar, no battery carry-over). Deletes the
# per-iteration charger occupancy dump of finished iterations other than 25 and 50 while it runs.
cd "$(dirname "$0")"; J=../../../tools/jdk-17.0.19+10/bin/java; n=w_gasfb4_baseline_25pct; R=output/runs_2026
$J -Dlog4j2.configurationFile=log4j2_quiet.xml --add-opens java.base/java.lang=ALL-UNNAMED --add-opens java.base/java.util=ALL-UNNAMED \
   --add-opens java.base/java.lang.reflect=ALL-UNNAMED --add-opens java.base/java.nio=ALL-UNNAMED --add-opens java.base/sun.nio.ch=ALL-UNNAMED \
   -Xmx32g -cp ../../target/UrbanEV-Maryland-1.0-jar-with-dependencies.jar se.umd.MdEVMain config_$n.xml > $R/${n}_launch.log 2>&1 &
P=$!
while kill -0 $P 2>/dev/null; do
  last=$(ls $R/$n/ITERS 2>/dev/null | sed 's/it\.//' | sort -n | tail -1)
  for f in $R/$n/ITERS/it.*/*.charger_occupancy_absolute.xy.gz; do [ -f "$f" ] || continue
    k=$(basename "$(dirname "$f")" | sed 's/it\.//'); [ "$k" = 25 ] || [ "$k" = 50 ] || [ "$k" -ge "$last" ] || rm -f "$f"; done
  sleep 240
done
[ -f $R/$n/output_plans.xml.gz ] && echo "[w baseline] ALL COMPLETE" || echo "[w baseline] FAIL"
