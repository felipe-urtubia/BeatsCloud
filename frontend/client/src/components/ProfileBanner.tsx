import React, { useState } from 'react';
import defaultProfileBanner from '../assets/default-profile-banner.svg';

interface ProfileBannerProps {
  src?: string | null;
  name: string;
}

// Key the inner component by source so an updated profile retries its new image.
function BannerImage({ src, name }: { src: string; name: string }) {
  const [failed, setFailed] = useState(false);
  const image = failed ? defaultProfileBanner : src;
  return (
    <img
      src={image}
      alt={`Portada de ${name}`}
      data-profile-banner="true"
      className="w-full h-full object-cover"
      onError={image === defaultProfileBanner ? undefined : () => setFailed(true)}
    />
  );
}

export function ProfileBanner({ src, name }: ProfileBannerProps) {
  const image = src?.trim() || defaultProfileBanner;
  return <BannerImage key={image} src={image} name={name} />;
}
