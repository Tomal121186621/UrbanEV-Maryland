#!/bin/bash
# Second attempt of the $2.00 public surcharge. In the first attempt (kept as w_sw_pub_200c_v1) sessions tagged
# "charging-L2F" were billed at the untyped public price, which did not carry the surcharge (see lump() in
# week_strategy.py). The configuration now adds the surcharge to that price too. Same jar, flags, heap and start plans.
cd "$(dirname "$0")"; J=../../../tools/jdk-17.0.19+10/bin/java; R=output/runs_2026; L=$R/w_pub200_fix.log; n=sw_pub_200c
if [ -e $R/w_$n ] || ! grep -q 'name="publicChargingCost" value="2.400"' config_w_$n.xml; then echo "[blocked] w_$n $(date)" >> $L; exit 1; fi
echo "[start] w_$n $(date)" >> $L
$J -DhomeTouPricing=false -DdwellAtValueOfTime=true -DbevEmergencyFastCharge=true -DemergencyDcKw=75 -DbetaMoneyFromValueOfTime=true \
   -Dlog4j2.configurationFile=log4j2_quiet.xml --add-opens java.base/java.lang=ALL-UNNAMED --add-opens java.base/java.util=ALL-UNNAMED \
   --add-opens java.base/java.lang.reflect=ALL-UNNAMED --add-opens java.base/java.nio=ALL-UNNAMED --add-opens java.base/sun.nio.ch=ALL-UNNAMED \
   -Xmx15g -cp ../../target/UrbanEV-Maryland-1.0-md4.jar se.umd.MdEVMain config_w_$n.xml > $R/w_${n}_launch.log 2>&1
[ -f $R/w_$n/output_plans.xml.gz ] && echo "[done] w_$n $(date)" >> $L || echo "[fail] w_$n $(date)" >> $L
