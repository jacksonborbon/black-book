// Finds routes in the browser, the same way graph.py does. The tests compare the two.
// People are numbers (their position in data.people). The person asking is either a
// member of the team ({ member: 0 }) or anyone else in the network ({ person: 12 }).
const Routes = (() => {
  function network(data, from) {
    const start = from.person ?? data.people.length;
    const near = Array.from({ length: data.people.length + 1 }, () => []);
    const connect = (a, b, strength) => {
      const chance = data.odds[strength - 1];
      const value = a === start || b === start ? chance : chance * data.favorCost;
      near[a].push({ to: b, strength, value });
      near[b].push({ to: a, strength, value });
    };
    for (const [a, b, strength] of data.links) connect(a, b, strength);
    if (from.member !== undefined) {
      data.people.forEach((person, i) => {
        if (person.knownBy[from.member]) connect(start, i, person.knownBy[from.member]);
      });
    }
    return { start, near, data };
  }

  // Dijkstra's algorithm. Returns the previous person on the best route to everyone.
  function explore(net, cost, canPassThrough) {
    const size = net.near.length;
    const total = new Array(size).fill(Infinity);
    const previous = new Array(size).fill(-1);
    const done = new Array(size).fill(false);
    total[net.start] = 0;
    for (;;) {
      let next = -1;
      for (let i = 0; i < size; i++) {
        if (!done[i] && total[i] < Infinity && (next < 0 || total[i] < total[next])) next = i;
      }
      if (next < 0) return previous;
      done[next] = true;
      if (next !== net.start && !canPassThrough(next)) continue;
      for (const edge of net.near[next]) {
        const sum = total[next] + cost(edge);
        if (sum < total[edge.to]) {
          total[edge.to] = sum;
          previous[edge.to] = next;
        }
      }
    }
  }

  function follow(net, previous, target) {
    if (target !== net.start && previous[target] < 0) return null;
    const people = [target];
    while (people[0] !== net.start) people.unshift(previous[people[0]]);
    const strengths = [];
    let score = 1;
    for (let i = 1; i < people.length; i++) {
      const edge = net.near[people[i - 1]].find((e) => e.to === people[i]);
      strengths.push(edge.strength);
      score *= edge.value;
    }
    return { people, strengths, score, steps: strengths.length };
  }

  // The best route to everyone, skipping people who should not be asked.
  function best(net) {
    const askable = (i) => !net.data.people[i].doNotAsk;
    const previous = explore(net, (edge) => -Math.log(edge.value), askable);
    return (target) => follow(net, previous, target);
  }

  // The fewest steps to everyone. Between equally short chains, the stronger one wins.
  function shortest(net) {
    const previous = explore(net, (edge) => 1000 - Math.log(edge.value), () => true);
    return (target) => follow(net, previous, target);
  }

  return { network, best, shortest };
})();
if (typeof module !== "undefined") module.exports = Routes;
