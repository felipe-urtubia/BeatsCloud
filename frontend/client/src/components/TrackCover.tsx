import React, { useState } from 'react';
import type { ResourceType } from '../types';
import { defaultTrackCover, resolveTrackCover } from '../api/mappers';

type Props = Omit<React.ImgHTMLAttributes<HTMLImageElement>, 'onError'> & {
  resourceType: ResourceType;
};

function CoverImage({ src, resourceType, ...props }: Props) {
  const [failed, setFailed] = useState(false);
  const fallback = defaultTrackCover(resourceType);
  const selected = resolveTrackCover(src, resourceType);
  const effective = failed ? fallback : selected;
  return (
    <img
      {...props}
      src={effective}
      data-track-cover={resourceType}
      onError={() => {
        if (!failed && selected !== fallback) setFailed(true);
      }}
    />
  );
}

export function TrackCover(props: Props) {
  return <CoverImage key={JSON.stringify([props.src, props.resourceType])} {...props} />;
}
