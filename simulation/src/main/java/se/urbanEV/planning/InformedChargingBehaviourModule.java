package se.urbanEV.planning;

import org.matsim.api.core.v01.Coord;
import org.matsim.api.core.v01.Scenario;
import org.matsim.api.core.v01.network.Node;
import org.matsim.api.core.v01.population.Activity;
import org.matsim.api.core.v01.population.Person;
import org.matsim.api.core.v01.population.PlanElement;
import org.matsim.core.utils.collections.QuadTree;
import se.urbanEV.infrastructure.ChargerSpecification;
import se.urbanEV.infrastructure.ChargingInfrastructureSpecification;

import java.util.ArrayList;
import java.util.Collection;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * Opportunity- and dwell-aware charging replanning operator.
 *
 * <p>The stock {@link ChangeChargingBehaviourModule} proposes charging by drawing an activity
 * uniformly at random and a charger type uniformly at random over the vehicle's compatible
 * connectors. It never consults charger locations, so it routinely tags activities that have
 * no reachable charger — those plans can only fail in the mobsim, and the iteration's
 * innovation for that agent is wasted. It is also blind to dwell time, so a two-minute stop
 * is as likely to be proposed as an eight-hour one.
 *
 * <p>This operator keeps the surrounding machinery (strategy weights, selection, scoring)
 * byte-identical and changes only the proposal distribution:
 *
 * <ul>
 *   <li><b>Opportunity-aware</b> — an activity is a candidate only if a compatible public
 *       charger lies within the same search radius the mobsim will later use, so proposals
 *       are feasible by construction. Private home/work chargers bypass the check, since
 *       ownership already establishes availability.</li>
 *   <li><b>Dwell-weighted</b> — candidates are weighted by how long the vehicle actually
 *       stands there, because dwell governs how much energy a stop can deliver.</li>
 *   <li><b>Need-aware type choice</b> — fast charging is proposed preferentially at short
 *       stops and slow charging at long ones, rather than uniformly.</li>
 *   <li><b>Marginal-value removal</b> — removal targets the least productive charging stop
 *       (shortest dwell) rather than a uniformly random one.</li>
 * </ul>
 *
 * <p>All choices remain stochastic, weighted rather than greedy. The co-evolutionary selector
 * still requires a diverse plan set, so this narrows the proposal distribution toward feasible
 * and useful moves without collapsing it onto a single deterministic candidate.
 */
public class InformedChargingBehaviourModule extends ChangeChargingBehaviourModule {

    /** Dwell below which a stop is treated as fast-charge territory. */
    private static final double SHORT_DWELL_S = 45 * 60.0;
    /** Dwell contributions saturate here; an overnight stop is not 10x better than 8 hours. */
    private static final double DWELL_CAP_S = 8 * 3600.0;
    /** Assumed dwell when an activity has no defined end time (final activity of the day). */
    private static final double OPEN_ENDED_DWELL_S = 10 * 3600.0;

    private final int searchRadius;
    /** Public chargers indexed by connector type for radius queries. */
    private final Map<String, QuadTree<ChargerSpecification>> publicByType = new HashMap<>();

    InformedChargingBehaviourModule(Scenario scenario, ChargingInfrastructureSpecification infrastructure) {
        super(scenario);
        this.searchRadius = evCfg.getParkingSearchRadius();

        double minX = Double.MAX_VALUE, minY = Double.MAX_VALUE;
        double maxX = -Double.MAX_VALUE, maxY = -Double.MAX_VALUE;
        for (Node n : scenario.getNetwork().getNodes().values()) {
            Coord c = n.getCoord();
            minX = Math.min(minX, c.getX());
            minY = Math.min(minY, c.getY());
            maxX = Math.max(maxX, c.getX());
            maxY = Math.max(maxY, c.getY());
        }
        for (ChargerSpecification ch : infrastructure.getChargerSpecifications().values()) {
            // Private (allowlist-gated) chargers are reachable only by their owner and are
            // handled by the home/work branches, so they must not enter the public index.
            if (!ch.getAllowedVehicles().isEmpty()) {
                continue;
            }
            String type = normalizeType(ch.getChargerType());
            QuadTree<ChargerSpecification> qt = publicByType.get(type);
            if (qt == null) {
                qt = new QuadTree<>(minX, minY, maxX, maxY);
                publicByType.put(type, qt);
            }
            qt.put(ch.getCoord().getX(), ch.getCoord().getY(), ch);
        }
    }

    /** "L2F" (free public L2) shares the L2 connector; the mobsim normalizes it the same way. */
    private static String normalizeType(String chargerType) {
        return chargerType;
    }

    /** Plugs of the given type reachable from a coordinate. Zero means the proposal must fail. */
    private int plugsNear(Coord coord, String type) {
        QuadTree<ChargerSpecification> qt = publicByType.get(type);
        if (qt == null) {
            return 0;
        }
        Collection<ChargerSpecification> found = qt.getDisk(coord.getX(), coord.getY(), searchRadius);
        int plugs = 0;
        for (ChargerSpecification ch : found) {
            plugs += ch.getPlugCount();
        }
        return plugs;
    }

    /**
     * Dwell at the activity at {@code idx}, approximated from plan end times.
     *
     * <p>Activity start times are generally undefined in a plan (the mobsim determines them),
     * so this uses the gap between consecutive activity end times. That includes the
     * intervening travel time and therefore overstates dwell, but it is monotone in dwell,
     * which is all a sampling weight requires.
     */
    private static double dwellSeconds(List<PlanElement> planElements, int idx) {
        Activity act = (Activity) planElements.get(idx);
        if (act.getEndTime().isUndefined()) {
            return OPEN_ENDED_DWELL_S;
        }
        double end = act.getEndTime().seconds();
        for (int j = idx - 1; j >= 0; j--) {
            if (planElements.get(j) instanceof Activity) {
                Activity prev = (Activity) planElements.get(j);
                if (prev.getEndTime().isDefined()) {
                    return Math.max(0.0, end - prev.getEndTime().seconds());
                }
                break;
            }
        }
        return Math.max(0.0, end);
    }

    private static double dwellWeight(double dwellS) {
        // Square root so that weight grows with dwell but with diminishing returns.
        return Math.sqrt(Math.min(dwellS, DWELL_CAP_S) / 3600.0) + 0.1;
    }

    @Override
    protected void addChargingActivity(List<PlanElement> planElements,
                                       ArrayList<Integer> noChargingActIds,
                                       Person person) {
        if (noChargingActIds.isEmpty()) {
            return;
        }
        Set<String> eligible = eligibleTypesFor(person);

        List<Integer> candIdx = new ArrayList<>();
        List<String> candType = new ArrayList<>();
        List<Double> candWeight = new ArrayList<>();

        for (int actId : noChargingActIds) {
            Activity act = (Activity) planElements.get(actId);
            String baseType = act.getType();
            double dwellS = dwellSeconds(planElements, actId);
            double wDwell = dwellWeight(dwellS);

            boolean privateHome = baseType != null && baseType.startsWith("home") && hasHomeCharger(person);
            boolean privateWork = baseType != null && baseType.startsWith("work") && hasWorkCharger(person);
            if (privateHome || privateWork) {
                // Owned charger: availability is guaranteed, no spatial test needed. A null
                // type marks the legacy untagged suffix the mobsim expects for private plugs.
                candIdx.add(actId);
                candType.add(null);
                candWeight.add(wDwell);
                continue;
            }

            for (String type : eligible) {
                int plugs = plugsNear(act.getCoord(), type);
                if (plugs == 0) {
                    continue;   // no reachable charger: the mobsim could only mark this failed
                }
                double wType = Math.log1p(plugs) * typeFit(type, dwellS);
                if (wType <= 0.0) {
                    continue;
                }
                candIdx.add(actId);
                candType.add(type);
                candWeight.add(wDwell * wType);
            }
        }

        if (candIdx.isEmpty()) {
            // Nowhere feasible to charge. Falling back to the stock uniform proposal would
            // re-introduce a guaranteed-failed plan, so make no change this round.
            return;
        }

        double total = 0.0;
        for (double w : candWeight) {
            total += w;
        }
        double draw = total * random.nextDouble();
        int pick = candWeight.size() - 1;
        for (int i = 0; i < candWeight.size(); i++) {
            draw -= candWeight.get(i);
            if (draw <= 0.0) {
                pick = i;
                break;
            }
        }

        Activity selected = (Activity) planElements.get(candIdx.get(pick));
        String type = candType.get(pick);
        if (type == null) {
            selected.setType(selected.getType() + CHARGING_IDENTIFIER);
        } else {
            selected.setType(selected.getType() + CHARGING_TYPE_SEP + type);
        }
    }

    /** Preference for a connector type given how long the vehicle will stand there. */
    private static double typeFit(String type, double dwellS) {
        boolean fast = type.startsWith("DCFC");
        if (dwellS < SHORT_DWELL_S) {
            return fast ? 1.5 : 0.5;    // brief stop: slow charging delivers little
        }
        return fast ? 0.5 : 1.5;        // long stop: no reason to pay fast-charge rates
    }

    @Override
    protected void removeChargingActivity(List<PlanElement> planElements,
                                          ArrayList<Integer> successfulChargingActIds) {
        if (successfulChargingActIds.isEmpty()) {
            return;
        }
        // Weight removal toward the least productive stop: the shorter the dwell, the less
        // energy it can have delivered for the inconvenience it imposed.
        List<Double> w = new ArrayList<>(successfulChargingActIds.size());
        double total = 0.0;
        for (int actId : successfulChargingActIds) {
            double inv = 1.0 / dwellWeight(dwellSeconds(planElements, actId));
            w.add(inv);
            total += inv;
        }
        double draw = total * random.nextDouble();
        int pick = w.size() - 1;
        for (int i = 0; i < w.size(); i++) {
            draw -= w.get(i);
            if (draw <= 0.0) {
                pick = i;
                break;
            }
        }
        super.removeChargingActivity(planElements,
                new ArrayList<>(List.of(successfulChargingActIds.get(pick))));
    }
}
