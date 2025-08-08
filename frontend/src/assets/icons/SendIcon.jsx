import React from 'react';

const SendIcon = (props) => {
  return (
    <svg
      width="26"
      height="26"
      viewBox="0 0 26 26"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      {...props} // This allows passing other props like className, style, etc.
    >
      <path
        d="M8.01629 6.84702L17.214 3.78113C21.3415 2.40527 23.5841 4.65864 22.219 8.78622L19.1532 17.9839C17.0948 24.1698 13.7147 24.1698 11.6564 17.9839V17.9839C11.0835 16.2653 9.73489 14.9167 8.01629 14.3438V14.3438C1.83035 12.2854 1.83035 8.91622 8.01629 6.84702Z"
        stroke="#3C445C"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M10.9529 14.7873L14.8313 10.8981"
        stroke="#3C445C"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
};

export default SendIcon;
