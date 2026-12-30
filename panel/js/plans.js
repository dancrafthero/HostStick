/* Plans: an idea for an official relay. Nothing is for sale. */
(function (HS) {
  const GITHUB = 'https://github.com/dancrafthero/HostStick',
    YOUTUBE = 'https://www.youtube.com/@HostStick';
  const PLANS = [
    [
      'Basic',
      'about $3 AUD a month',
      [
        'Managed relay, so you do not have to run one yourself',
        'One random address for all your servers, with different ports',
        'Up to 5 active server tunnels',
        'Your home address stays hidden',
      ],
    ],
    [
      'Plus',
      'about $7 AUD a month',
      [
        'Everything in Basic',
        'Your own address, for example yourname.hoststick.gg',
        'Up to 20 active server tunnels',
        'Choose the region of your relay (planned for later)',
      ],
    ],
  ];
  const plan = ([name, price, points]) =>
    `<section class="stack"><div><h3>${name}</h3><p class="muted">${price}, estimated</p></div><ul class="bullets">${points.map(p => `<li>${p}</li>`).join('')}</ul></section>`;
  const out = 'target="_blank" rel="noopener"';
  HS.screens.plans = {
    render: () => `${HS.pageHead('Plans', 'HostStick is free and open source. There is no paid plan, no account and nothing to buy.')}
<section class="stack"><h2>What an official relay could look like</h2><p class="measure">You can run your own relay for free, and that stays so. If enough people use HostStick, there may one day be an official relay for those who do not want to run one. It would be optional. These are ideas, not offers.</p></section>
<div class="cols even">${PLANS.map(plan).join('')}</div>
<section class="stack"><h2>Help make it happen</h2><p class="measure">Try HostStick, tell people about it and say what you think. A star on GitHub or a subscription on YouTube really helps.</p><div class="cluster">${HS.btn('Open GitHub', { href: GITHUB, attrs: out })}${HS.btn('Open YouTube', { href: YOUTUBE, attrs: out })}</div></section>`,
  };
})(window.HS);
