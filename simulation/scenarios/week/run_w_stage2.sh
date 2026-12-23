#!/bin/bash
# Convergence test: a second stage of 50 iterations for the no-policy reference and the two surcharge runs, each starting
# from its own first-stage plans (same jar, flags and settings). Starts each as soon as its first stage has finished.
# The full-fleet baseline chain starts after these three have finished.
cd "$(dirname "$0")"; J=../../../tools/jdk-17.0.19+10/bin/java; R=output/runs_2026; L=$R/w_stage2_chain.log; pids=()
for n in ms_ref_base sw_pub_200c sw_home_22c; do
  until [ -f $R/w_$n/output_plans.xml.gz ] && ! ps -C java -o args= | grep -q "config_w_$n[.]xml" && [ "$(awk '/MemAvailable/{print int($2/1048576)}' /proc/meminfo)" -ge 20 ]; do sleep 60; done
  if [ ! -f $R/w_${n}_b/output_plans.xml.gz ]; then
    echo "[start] w_${n}_b $(date)" >> $L
    $J -DhomeTouPricing=false -DdwellAtValueOfTime=true -DbevEmergencyFastCharge=true -DemergencyDcKw=75 -DbetaMoneyFromValueOfTime=true \
       -Dlog4j2.configurationFile=log4j2_quiet.xml --add-opens java.base/java.lang=ALL-UNNAMED --add-opens java.base/java.util=ALL-UNNAMED \
       --add-opens java.base/java.lang.reflect=ALL-UNNAMED --add-opens java.base/java.nio=ALL-UNNAMED --add-opens java.base/sun.nio.ch=ALL-UNNAMED \
       -Xmx15g -cp ../../target/UrbanEV-Maryland-1.0-md4.jar se.umd.MdEVMain config_w_${n}_b.xml > $R/w_${n}_b_launch.log 2>&1 &
    pids+=($!); sleep 240
  fi
done
for p in "${pids[@]}"; do wait $p; done
for n in ms_ref_base sw_pub_200c sw_home_22c; do [ -f $R/w_${n}_b/output_plans.xml.gz ] && echo "[done] w_${n}_b $(date)" >> $L || echo "[fail] w_${n}_b $(date)" >> $L; done
echo "[stage2 end] $(date)" >> $L
exec ./run_w_baseline_100.sh
