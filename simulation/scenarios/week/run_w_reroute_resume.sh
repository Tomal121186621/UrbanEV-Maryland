#!/bin/bash
# Restart of the three runs with route choice (no-toll reference sw_base_r, corridor toll sw_T5r, interstate toll
# sw_T6r) from their own iteration-25 plans, with the replanning weights of week_strategy.py. The first attempt of
# sw_T6r stopped at iteration 41 ("No strategy found ... criticalSOC"); the other two had the same weights and were
# stopped before that point so that all three are treated alike. The first attempts are kept as w_<name>_p1.
# Iterations 25-50; innovation off after iteration 40 as in every other run. Same jar, flags and heap.
# The scheduler is held (week_workers.txt = 0) while these run and released (3) when they end.
cd "$(dirname "$0")"; J=../../../tools/jdk-17.0.19+10/bin/java; R=output/runs_2026; L=$R/w_reroute_resume.log; pids=()
for n in sw_T6r sw_base_r sw_T5r; do
  if [ ! -f $R/w_${n}_p1/ITERS/it.25/25.plans.xml.gz ] || [ -e $R/w_$n ]; then echo "[blocked] w_$n $(date)" >> $L; continue; fi   # MATSim deletes an existing output directory
  echo "[start] w_$n from iteration 25 $(date)" >> $L
  $J -DhomeTouPricing=false -DdwellAtValueOfTime=true -DbevEmergencyFastCharge=true -DemergencyDcKw=75 -DbetaMoneyFromValueOfTime=true \
     -Dlog4j2.configurationFile=log4j2_quiet.xml --add-opens java.base/java.lang=ALL-UNNAMED --add-opens java.base/java.util=ALL-UNNAMED \
     --add-opens java.base/java.lang.reflect=ALL-UNNAMED --add-opens java.base/java.nio=ALL-UNNAMED --add-opens java.base/sun.nio.ch=ALL-UNNAMED \
     -Xmx15g -cp ../../target/UrbanEV-Maryland-1.0-md4.jar se.umd.MdEVMain config_w_${n}_resume.xml > $R/w_${n}_resume_launch.log 2>&1 &
  pids+=($!); sleep 120
done
for p in "${pids[@]}"; do wait $p; done
for n in sw_T6r sw_base_r sw_T5r; do [ -f $R/w_$n/output_plans.xml.gz ] && echo "[done] w_$n $(date)" >> $L || echo "[fail] w_$n $(date)" >> $L; done
echo 3 > week_workers.txt; echo "[resume end] $(date)" >> $L
