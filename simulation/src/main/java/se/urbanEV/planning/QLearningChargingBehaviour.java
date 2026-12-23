package se.urbanEV.planning;

import org.matsim.api.core.v01.Scenario;
import org.matsim.core.api.experimental.events.EventsManager;
import org.matsim.core.replanning.PlanStrategy;
import org.matsim.core.replanning.PlanStrategyImpl;
import org.matsim.core.replanning.selectors.RandomPlanSelector;
import se.urbanEV.infrastructure.ChargingInfrastructureSpecification;

import javax.inject.Inject;
import javax.inject.Provider;

/**
 * Strategy provider for {@link QLearningChargingModule}.
 *
 * <p>Two deliberate departures from {@link ChangeChargingBehaviour}, both fixing defects found by
 * audit rather than stylistic preferences:
 *
 * <ol>
 *   <li><b>The module is a singleton and is registered as an events handler exactly once.</b> The
 *       stock provider calls {@code new Module(...)} and {@code addHandler(...)} inside
 *       {@code get()}, and MATSim calls {@code get()} once per {@code strategysettings} entry
 *       naming the strategy -- so with two subpopulations the handler is registered twice, every
 *       scoring event is processed twice, and two instances hold two independent RNG streams. A
 *       learner cannot tolerate that: its Q table would be trained on duplicated experience and
 *       split across two tables.</li>
 *   <li><b>Mutation selects a random plan, not the best one.</b> The stock provider mutates a plan
 *       chosen by {@code ExpBetaPlanSelector}, which is exploitative -- it copies the incumbent and
 *       perturbs it, suppressing choice-set diversity. MATSim's own innovative strategies use
 *       {@link RandomPlanSelector}. For learning we want experience spread across the plan set, not
 *       concentrated on the current best.</li>
 * </ol>
 */
public class QLearningChargingBehaviour implements Provider<PlanStrategy> {

    private final EventsManager eventsManager;
    private final Scenario scenario;
    private final ChargingInfrastructureSpecification chargingInfrastructure;

    /** Shared across every strategy instance, so one policy is trained on all experience. */
    private static QLearningChargingModule sharedModule;

    @Inject
    public QLearningChargingBehaviour(EventsManager eventsManager, Scenario scenario,
                                      ChargingInfrastructureSpecification chargingInfrastructure) {
        this.eventsManager = eventsManager;
        this.scenario = scenario;
        this.chargingInfrastructure = chargingInfrastructure;
    }

    @Override
    public PlanStrategy get() {
        synchronized (QLearningChargingBehaviour.class) {
            if (sharedModule == null) {
                sharedModule = new QLearningChargingModule(scenario, chargingInfrastructure);
                eventsManager.addHandler(sharedModule);   // exactly once
            }
        }
        return new PlanStrategyImpl.Builder(new RandomPlanSelector<>())
                .addStrategyModule(sharedModule)
                .build();
    }
}
