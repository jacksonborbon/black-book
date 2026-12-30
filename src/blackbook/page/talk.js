// What to bring up when asking for an introduction, and a draft of each email. This says
// the same things as talk.py and emails.py. The tests compare them word for word.
const Talk = (() => {
  const MOST = 4;
  const QUIET_DAYS = 180;
  const ROLE = /(er|or|ist|ian|yst|ant|gent|dent|tect|man)$/;
  const ROLE_WORDS = ["artist", "chef", "clerk", "coach", "cook", "dj", "mc", "nurse", "pilot"];
  const MONTHS = "January February March April May June July August September October November December".split(" ");

  const lowered = (list) => list.map((value) => value.toLowerCase());
  const shared = (one, two) => one.filter((value) => lowered(two).includes(value.toLowerCase()));
  const others = (mine, theirs) => theirs.filter((value) => !lowered(mine).includes(value.toLowerCase()));
  const does = (person) => [person.profession, ...person.also].filter(Boolean);
  const join = (words) => (words.length < 3 ? words.join(" and ") : `${words.slice(0, -1).join(", ")}, and ${words.at(-1)}`);

  // A first name, unless the other person has the same one.
  function short(name, other = "") {
    const first = name.split(/\s+/)[0];
    return other && first === other.split(/\s+/)[0] ? name : first;
  }

  // Words that name a person, such as "Guitarist", as opposed to a thing, like "Photography".
  function isRole(text) {
    const word = text.split(/\s+/).at(-1).toLowerCase();
    return ROLE_WORDS.includes(word) || ROLE.test(word);
  }
  const initials = (word) => word === word.toUpperCase() && word !== word.toLowerCase();
  const lower = (text) => text.split(/\s+/).map((word) => (initials(word) ? word : word.toLowerCase())).join(" ");
  function plural(text) {
    const word = lower(text);
    if (word.endsWith("man")) return `${word.slice(0, -3)}men`;
    return word + (/(s|x|ch|sh)$/.test(word) ? "es" : "s");
  }
  const article = (text) => `${"aeiou".includes(lower(text)[0]) ? "an" : "a"} ${lower(text)}`;

  function history(data, asker, person) {
    const points = [];
    if (quiet(data, person)) {
      const [year, month] = person.lastContact.split("-").map(Number);
      points.push(`Last talked in ${MONTHS[month - 1]} ${year}, so catch up first.`);
    }
    if (asker.name === data.team[0] && person.metAt) points.push(`You met at ${person.metAt}.`);
    return points;
  }

  function common(one, two) {
    const pair = `${short(one.name, two.name)} and ${short(two.name, one.name)}`;
    const points = [];
    const both = shared(does(one), does(two));
    const roles = both.filter(isRole).map(plural);
    const things = both.filter((name) => !isRole(name)).map(lower);
    if (roles.length) points.push(`${pair} are both ${join(roles)}.`);
    if (things.length) points.push(`${pair} both do ${join(things)}.`);
    const topics = shared(one.topics, two.topics);
    if (topics.length) points.push(`${pair} are both into ${join(topics)}.`);
    if (one.city && one.city.toLowerCase() === two.city.toLowerCase()) points.push(`${pair} are both in ${two.city}.`);
    return points;
  }

  function link(first, following) {
    const projects = shared(first.projects, following.projects);
    if (projects.length) {
      return [`${short(first.name, following.name)} worked with ${short(following.name, first.name)} on ${join(projects)}.`];
    }
    return common(first, following).slice(0, 1);
  }

  // Up to two other people they both know, closest first.
  function bothKnow(net, target, introducer) {
    const skip = [net.start, target, introducer];
    const theirs = new Map(net.near[target].map((edge) => [edge.to, edge.strength]));
    return net.near[net.start]
      .filter((edge) => theirs.has(edge.to) && !skip.includes(edge.to) && !net.data.people[edge.to].doNotAsk)
      .sort((a, b) => b.strength - a.strength || theirs.get(b.to) - theirs.get(a.to) || a.to - b.to)
      .slice(0, 2)
      .map((edge) => net.data.people[edge.to].name);
  }

  function mutual(net, asker, route) {
    const target = route.people.at(-1);
    const names = bothKnow(net, target, route.people.at(-2));
    const name = net.data.people[target].name;
    return names.length ? [`${short(asker.name, name)} and ${short(name, asker.name)} both know ${join(names)}.`] : [];
  }

  function about(asker, person) {
    const name = short(person.name);
    const points = [];
    const topics = others(asker.topics, person.topics);
    if (topics.length) points.push(`${name} is into ${join(topics)}.`);
    const also = others(does(asker), person.also);
    if (also.length && also.every(isRole)) points.push(`On the side, ${name} is ${join(also.map(article))}.`);
    else if (also.length) points.push(`On the side: ${join(also.map(lower))}.`);
    if (person.projects.length) points.push(`${name} worked on ${join(person.projects.slice(0, 2))}.`);
    return points;
  }

  // One entry for the first person to ask, if there is one, then one for the person wanted.
  function points(net, route, asker) {
    const { data } = net;
    const target = data.people[route.people.at(-1)];
    const talks = [];
    if (route.steps > 1) {
      const [first, following] = route.people.slice(1, 3).map((i) => data.people[i]);
      const say = [...history(data, asker, first), ...common(asker, first), ...link(first, following)];
      talks.push({ person: first.name, asking: true, points: say.slice(0, MOST) });
    }
    const before = route.steps > 1 ? [] : history(data, asker, target);
    const say = [...before, ...common(asker, target), ...mutual(net, asker, route), ...about(asker, target)];
    talks.push({ person: target.name, asking: false, points: say.slice(0, MOST) });
    return talks;
  }

  function quiet(data, person) {
    return person.lastContact && (Date.parse(data.today) - Date.parse(person.lastContact)) / 86400000 > QUIET_DAYS;
  }

  function catchUp(data, asker, person, rating) {
    if (asker.name === data.team[0] && rating <= 2 && person.metAt) {
      return `We met at ${person.metAt}, and I hope you've been doing well.`;
    }
    return quiet(data, person) ? "It's been a while, and I hope you've been doing well." : "I hope you're doing well.";
  }

  // One thing to break the ice with somebody new.
  function inCommon(asker, person, names) {
    const [both] = shared(does(asker), does(person));
    if (both) return isRole(both) ? `I hear you're ${article(both)} too.` : `I hear you do ${lower(both)} too.`;
    const topics = shared(asker.topics, person.topics);
    if (topics.length) return `I hear you're into ${join(topics)}, and so am I.`;
    if (names.length) return `I think we both know ${join(names)}.`;
    return person.topics.length ? `I hear you're into ${join(person.topics)}.` : "";
  }

  function jobOf(person) {
    if (person.role && person.company) return ` (${person.role} at ${person.company})`;
    return person.role || person.company ? ` (${person.role || person.company})` : "";
  }

  function introduce(person, following, target, goal, met) {
    const favor = `Would you be open to ${met ? "putting us back in touch" : "introducing us"}?`;
    const projects = shared(person.projects, following.projects);
    const how = projects.length ? ` from ${join(projects)}` : "";
    const who = `${target.name}${jobOf(target)}${goal ? ` about ${goal}` : ""}`;
    const ask = following === target
      ? `I'm hoping to talk with ${who}. I think you two know each other${how}. ${favor}`
      : `I'm trying to get in touch with ${who}, and I think ${following.name} could help. I believe you two know each other${how}. ${favor}`;
    return [ask, "No pressure if it's not a good time. If it is, feel free to forward this along."];
  }

  function meet(person, goal) {
    const wish = goal ? `talk with you about ${goal}` : `hear more about what you're doing${person.company ? ` at ${person.company}` : ""}`;
    return [`I'd like to ${wish}. Do you have 20 minutes for a call in the next week or two?`];
  }

  function introduceQuickly(following, target, goal, met) {
    const who = `${target.name}${jobOf(target)}${goal ? ` about ${goal}` : ""}`;
    const favor = `Would you be up for ${met ? "putting us back in touch" : "introducing us"}?`;
    if (following === target) return [`I'm hoping to talk with ${who}. ${favor} No pressure if not.`];
    return [`I'm trying to get in touch with ${who}, and I think ${following.name} could help. ${favor} No pressure if not.`];
  }

  // One message per step, in the order they would go out.
  function emails(net, route, asker, goal = "") {
    const { data } = net;
    const wanted = goal.trim().replace(/\.+$/, "");
    const chain = route.people.slice(1).map((i) => data.people[i]);
    const target = chain.at(-1);
    const met = (n) => net.near[net.start].some((edge) => edge.to === route.people[n]);
    return chain.map((person, n) => {
      const introducer = n ? short(chain[n - 1].name, person.name) : "";
      const hello = n
        ? `Thanks for letting ${introducer} ${met(n + 1) ? "put us back in touch" : "introduce us"}.`
        : catchUp(data, asker, person, route.strengths[0]);
      const opening = n ? `${hello} ${inCommon(asker, person, bothKnow(net, route.people[n + 1], route.people[n]))}`.trim() : hello;
      const last = person === target;
      const subject = !last ? `Introduction to ${chain[n + 1].name}?` : n ? `${introducer}'s introduction` : "Do you have a few minutes?";
      const request = last ? meet(person, wanted) : introduce(person, chain[n + 1], target, wanted, met(n + 2));
      const from = asker.name === data.team[0] ? "[Your name]" : asker.name;
      const quick = last ? request : introduceQuickly(chain[n + 1], target, wanted, met(n + 2));
      let note = "";
      if (n) note = `Once ${introducer} introduces you, reply to that message. You won't need ${short(person.name)}'s email.`;
      else if (!person.email) note = `There's no email saved for ${short(person.name)}, so text or message them instead.`;
      return {
        to: person.name, address: person.email, subject,
        body: [`Hi ${short(person.name)},`, opening, ...request, `Thanks,\n${from}`].join("\n\n"),
        text: [`Hi ${short(person.name)}, it's ${from}.`, hello, ...quick].join(" "),
        note,
      };
    });
  }

  return { points, emails, article };
})();
if (typeof module !== "undefined") module.exports = Talk;
