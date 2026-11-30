export function storyIdentity(group){return group.community?{...group.community,display_name:group.community.name,username:group.community.slug}:group.author;}
export function storyHref(group){return group.community?`/c/${group.community.slug}`:`/u/${group.author.username}`;}
export function storyKey(group){return group.community?`community-${group.community.id}`:`user-${group.author.id}`;}
